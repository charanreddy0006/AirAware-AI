"""Air quality and geocoding orchestration service with 15-minute TTL caching."""

import asyncio
from datetime import UTC, datetime
from typing import Any

from app.clients.base import AirQualityProvider, GeocodingProvider
from app.schemas.air_quality import (
    AirQualityReport,
    HourlyForecastPoint,
    LocationResult,
    LocationSearchResponse,
    PollutantReadings,
    WeatherSnapshot,
)
from app.schemas.common import DataProvenance
from app.services.cache_service import TTLStore
from app.services.smog_analytics import (
    assess_stagnation_risk,
    classify_us_aqi,
    find_clean_air_windows,
    identify_dominant_pollutant,
)


def _opt_float(value: Any) -> float | None:
    """Convert numeric values to float while preserving None."""
    if value is None:
        return None
    return float(value)


def _opt_int(value: Any) -> int | None:
    """Convert numeric values to rounded int while preserving None."""
    if value is None:
        return None
    return round(float(value))


def _array_value(series: dict[str, Any], key: str, idx: int) -> Any:
    """Safely index an hourly array without raising on short or missing keys."""
    values = series.get(key)
    if not isinstance(values, list) or idx >= len(values):
        return None
    return values[idx]


class AirQualityService:
    """Fetches, normalizes, caches, and enriches Open-Meteo telemetry."""

    def __init__(
        self,
        geocoding_provider: GeocodingProvider,
        air_quality_provider: AirQualityProvider,
        telemetry_cache: TTLStore[AirQualityReport],
        stale_telemetry_cache: TTLStore[AirQualityReport] | None = None,
        geocoding_cache: TTLStore[LocationSearchResponse] | None = None,
    ) -> None:
        self._geocoding = geocoding_provider
        self._aq = air_quality_provider
        self._telemetry_cache = telemetry_cache
        self._stale_telemetry_cache = stale_telemetry_cache
        self._geocoding_cache = geocoding_cache
        self._inflight: dict[str, asyncio.Task[AirQualityReport]] = {}
        self._inflight_lock = asyncio.Lock()

    async def search_locations(self, query: str, count: int = 6) -> LocationSearchResponse:
        """Search cities via geocoding provider, preserving optional short caching."""
        normalized = query.strip()
        cache_key = f"geo:{normalized.lower()}:{count}"
        if self._geocoding_cache is not None:
            cached = self._geocoding_cache.get(cache_key)
            if cached is not None:
                return cached

        results = await self._geocoding.search_locations(normalized, count=count)
        response = LocationSearchResponse(query=normalized, results=results)
        if self._geocoding_cache is not None:
            self._geocoding_cache.set(cache_key, response)
        return response

    async def get_air_quality_report(
        self,
        latitude: float,
        longitude: float,
        timezone: str = "auto",
        location_name: str = "Selected Coordinates",
    ) -> AirQualityReport:
        """Return live or 15-min cached AirQualityReport with deterministic smog diagnostics."""
        cache_key = f"aq:{latitude:.4f}:{longitude:.4f}:{timezone}"
        cached = self._telemetry_cache.get(cache_key)
        if cached is not None:
            return self._with_cache_provenance(cached, location_name)

        async with self._inflight_lock:
            # Recheck after acquiring the lock so a just-completed request is reused.
            cached = self._telemetry_cache.get(cache_key)
            if cached is not None:
                return self._with_cache_provenance(cached, location_name)
            task = self._inflight.get(cache_key)
            if task is None:
                task = asyncio.create_task(
                    self._fetch_and_cache(cache_key, latitude, longitude, timezone, location_name)
                )
                self._inflight[cache_key] = task
                task.add_done_callback(
                    lambda completed: asyncio.create_task(
                        self._remove_inflight(cache_key, completed)
                    )
                )
        try:
            report = await asyncio.shield(task)
            return report.model_copy(
                update={"location": report.location.model_copy(update={"name": location_name})}
            )
        finally:
            if task.done():
                async with self._inflight_lock:
                    if self._inflight.get(cache_key) is task:
                        self._inflight.pop(cache_key, None)

    async def _remove_inflight(
        self, cache_key: str, task: asyncio.Task[AirQualityReport]
    ) -> None:
        async with self._inflight_lock:
            if self._inflight.get(cache_key) is task:
                self._inflight.pop(cache_key, None)

    @staticmethod
    def _with_cache_provenance(report: AirQualityReport, location_name: str) -> AirQualityReport:
        return report.model_copy(
            update={
                "location": report.location.model_copy(update={"name": location_name}),
                "current_provenance": report.current_provenance.model_copy(
                    update={"is_cached": True, "is_stale": False}
                ),
                "forecast_provenance": report.forecast_provenance.model_copy(
                    update={"is_cached": True, "is_stale": False}
                ),
            }
        )

    async def _fetch_and_cache(
        self,
        cache_key: str,
        latitude: float,
        longitude: float,
        timezone: str,
        location_name: str,
    ) -> AirQualityReport:
        try:
            raw = await self._aq.fetch_air_quality_and_weather(
                latitude=latitude,
                longitude=longitude,
                timezone=timezone,
            )
        except Exception:
            stale = self._stale_telemetry_cache.get(cache_key) if self._stale_telemetry_cache else None
            if stale is not None:
                return stale.model_copy(
                    update={
                        "location": stale.location.model_copy(update={"name": location_name}),
                        "current_provenance": stale.current_provenance.model_copy(
                            update={"is_cached": True, "is_stale": True}
                        ),
                        "forecast_provenance": stale.forecast_provenance.model_copy(
                            update={"is_cached": True, "is_stale": True}
                        ),
                    }
                )
            raise
        fetched_at = datetime.now(UTC)
        aq_data = raw.get("air_quality") or {}
        weather_data = raw.get("weather") or {}

        report = self._build_report(
            aq_data=aq_data,
            weather_data=weather_data,
            latitude=latitude,
            longitude=longitude,
            timezone=str(aq_data.get("timezone") or timezone),
            location_name=location_name,
            fetched_at=fetched_at,
        )
        self._telemetry_cache.set(cache_key, report)
        if self._stale_telemetry_cache is not None:
            self._stale_telemetry_cache.set(cache_key, report)
        return report

    def _build_report(
        self,
        *,
        aq_data: dict[str, Any],
        weather_data: dict[str, Any],
        latitude: float,
        longitude: float,
        timezone: str,
        location_name: str,
        fetched_at: datetime,
    ) -> AirQualityReport:
        """Parse raw Open-Meteo payloads without fabricating missing metrics."""
        aq_current = aq_data.get("current") or {}
        weather_current = weather_data.get("current") or {}
        aq_hourly = aq_data.get("hourly") or {}
        weather_hourly = weather_data.get("hourly") or {}

        weather_by_time = self._index_weather_hourly(weather_hourly)
        hourly_forecast = self._build_hourly_forecast(aq_hourly, weather_by_time)

        current_time = aq_current.get("time") or weather_current.get("time")
        current_blh = self._match_current_boundary_layer(
            current_time=current_time,
            weather_hourly=weather_hourly,
        )

        pollutants = PollutantReadings(
            pm2_5=_opt_float(aq_current.get("pm2_5")),
            pm10=_opt_float(aq_current.get("pm10")),
            nitrogen_dioxide=_opt_float(aq_current.get("nitrogen_dioxide")),
            sulphur_dioxide=_opt_float(aq_current.get("sulphur_dioxide")),
            ozone=_opt_float(aq_current.get("ozone")),
            carbon_monoxide=_opt_float(aq_current.get("carbon_monoxide")),
        )

        weather = WeatherSnapshot(
            temperature_c=_opt_float(weather_current.get("temperature_2m")),
            relative_humidity_pct=_opt_float(weather_current.get("relative_humidity_2m")),
            wind_speed_kmh=_opt_float(weather_current.get("wind_speed_10m")),
            wind_direction_deg=_opt_float(weather_current.get("wind_direction_10m")),
            surface_pressure_hpa=_opt_float(weather_current.get("surface_pressure")),
            boundary_layer_height_m=current_blh,
            precipitation_mm=_opt_float(weather_current.get("precipitation")),
        )

        current_us_aqi = _opt_int(aq_current.get("us_aqi"))
        current_eu_aqi = _opt_int(aq_current.get("european_aqi"))
        category, severity = classify_us_aqi(current_us_aqi)
        dominant = identify_dominant_pollutant(pollutants)
        inversion = assess_stagnation_risk(weather, pollutants)
        clean_windows = find_clean_air_windows(hourly_forecast)

        forecast_start = hourly_forecast[0].time if hourly_forecast else None
        resolved_lat = _opt_float(aq_data.get("latitude")) or latitude
        resolved_lon = _opt_float(aq_data.get("longitude")) or longitude

        return AirQualityReport(
            location=LocationResult(
                name=location_name,
                latitude=resolved_lat,
                longitude=resolved_lon,
                timezone=timezone,
            ),
            current_us_aqi=current_us_aqi,
            current_european_aqi=current_eu_aqi,
            category=category,
            severity=severity,
            dominant_pollutant=dominant,
            pollutants=pollutants,
            weather=weather,
            stagnation_risk=inversion,
            clean_air_windows=clean_windows,
            hourly_forecast=hourly_forecast,
            current_provenance=DataProvenance(
                provider="Open-Meteo Air Quality & Weather",
                data_kind="modeled_estimate",
                observed_at=str(current_time) if current_time else None,
                fetched_at=fetched_at,
                is_cached=False,
                station_note=(
                    "Current values are gridded atmospheric model estimates from Open-Meteo "
                    "(not physical ground-station observations)."
                ),
            ),
            forecast_provenance=DataProvenance(
                provider="Open-Meteo Air Quality & Weather",
                data_kind="forecast",
                observed_at=forecast_start,
                fetched_at=fetched_at,
                is_cached=False,
                station_note=(
                    "48-hour hourly forecast from Open-Meteo atmospheric & weather models; "
                    "actual local conditions may vary near traffic or industrial sources."
                ),
            ),
        )

    @staticmethod
    def _index_weather_hourly(weather_hourly: dict[str, Any]) -> dict[str, dict[str, float | None]]:
        """Map weather hourly timestamps to temperature, wind, and boundary layer height."""
        times = weather_hourly.get("time") or []
        indexed: dict[str, dict[str, float | None]] = {}
        for idx, time_str in enumerate(times):
            indexed[str(time_str)] = {
                "temperature_c": _opt_float(_array_value(weather_hourly, "temperature_2m", idx)),
                "wind_speed_kmh": _opt_float(_array_value(weather_hourly, "wind_speed_10m", idx)),
                "boundary_layer_height_m": _opt_float(
                    _array_value(weather_hourly, "boundary_layer_height", idx)
                ),
            }
        return indexed

    @staticmethod
    def _match_current_boundary_layer(
        *,
        current_time: Any,
        weather_hourly: dict[str, Any],
    ) -> float | None:
        """Match current hour prefix (YYYY-MM-DDTHH) to hourly boundary_layer_height."""
        times = weather_hourly.get("time") or []
        heights = weather_hourly.get("boundary_layer_height") or []
        if not times or not heights:
            return None

        if isinstance(current_time, str) and len(current_time) >= 13:
            hour_prefix = current_time[:13]
            for idx, ts in enumerate(times):
                if isinstance(ts, str) and ts.startswith(hour_prefix):
                    return _opt_float(_array_value(weather_hourly, "boundary_layer_height", idx))

        return _opt_float(heights[0])

    @staticmethod
    def _build_hourly_forecast(
        aq_hourly: dict[str, Any],
        weather_by_time: dict[str, dict[str, float | None]],
    ) -> list[HourlyForecastPoint]:
        """Combine hourly air-quality and weather arrays into typed forecast points."""
        times = aq_hourly.get("time") or []
        points: list[HourlyForecastPoint] = []
        for idx, raw_time in enumerate(times):
            time_str = str(raw_time)
            us_aqi = _opt_int(_array_value(aq_hourly, "us_aqi", idx))
            category, _ = classify_us_aqi(us_aqi)
            w = weather_by_time.get(time_str, {})
            points.append(
                HourlyForecastPoint(
                    time=time_str,
                    us_aqi=us_aqi,
                    european_aqi=_opt_int(_array_value(aq_hourly, "european_aqi", idx)),
                    category=category,
                    pm2_5=_opt_float(_array_value(aq_hourly, "pm2_5", idx)),
                    pm10=_opt_float(_array_value(aq_hourly, "pm10", idx)),
                    nitrogen_dioxide=_opt_float(_array_value(aq_hourly, "nitrogen_dioxide", idx)),
                    ozone=_opt_float(_array_value(aq_hourly, "ozone", idx)),
                    temperature_c=w.get("temperature_c"),
                    wind_speed_kmh=w.get("wind_speed_kmh"),
                    boundary_layer_height_m=w.get("boundary_layer_height_m"),
                )
            )
        return points
