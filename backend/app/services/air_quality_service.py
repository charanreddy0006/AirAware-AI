"""Air quality and geocoding orchestration service with 15-minute TTL caching."""

import asyncio
import logging
from dataclasses import dataclass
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

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProviderSnapshot:
    """Raw provider response and the time that provider response was retrieved."""

    payload: dict[str, Any]
    fetched_at: datetime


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
        geocoding_cache: TTLStore[LocationSearchResponse] | None = None,
        air_quality_cache: TTLStore[ProviderSnapshot] | None = None,
        stale_air_quality_cache: TTLStore[ProviderSnapshot] | None = None,
        weather_cache: TTLStore[ProviderSnapshot] | None = None,
        stale_weather_cache: TTLStore[ProviderSnapshot] | None = None,
    ) -> None:
        self._geocoding = geocoding_provider
        self._aq = air_quality_provider
        self._telemetry_cache = telemetry_cache
        self._geocoding_cache = geocoding_cache
        self._air_quality_cache = air_quality_cache or TTLStore(maxsize=256, ttl_seconds=900)
        self._stale_air_quality_cache = stale_air_quality_cache or TTLStore(
            maxsize=256, ttl_seconds=86400
        )
        self._weather_cache = weather_cache or TTLStore(maxsize=256, ttl_seconds=900)
        self._stale_weather_cache = stale_weather_cache or TTLStore(maxsize=256, ttl_seconds=86400)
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
        weather_provenance = report.weather_provenance
        return report.model_copy(
            update={
                "location": report.location.model_copy(update={"name": location_name}),
                "current_provenance": report.current_provenance.model_copy(
                    update={"is_cached": True}
                ),
                "forecast_provenance": report.forecast_provenance.model_copy(
                    update={"is_cached": True}
                ),
                "weather_provenance": (
                    weather_provenance.model_copy(
                        update={"is_cached": True}
                    )
                    if weather_provenance is not None
                    else None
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
        aq_snapshot = self._air_quality_cache.get(cache_key)
        weather_snapshot = self._weather_cache.get(cache_key)
        aq_cached = aq_snapshot is not None
        weather_cached = weather_snapshot is not None
        aq_failure: BaseException | None = None
        weather_failure: BaseException | None = None

        fetch_aq = aq_snapshot is None
        fetch_weather = weather_snapshot is None
        tasks: list[asyncio.Task[dict[str, Any]]] = []
        task_sources: list[str] = []
        if fetch_aq:
            tasks.append(asyncio.create_task(
                self._aq.fetch_air_quality_payload(latitude, longitude, timezone)
            ))
            task_sources.append("air_quality")
        if fetch_weather:
            tasks.append(asyncio.create_task(
                self._aq.fetch_weather_payload(latitude, longitude, timezone)
            ))
            task_sources.append("weather")

        results = await asyncio.gather(*tasks, return_exceptions=True) if tasks else []
        for source, result in zip(task_sources, results, strict=True):
            if isinstance(result, BaseException):
                if source == "air_quality":
                    aq_failure = result
                    aq_snapshot = self._stale_air_quality_cache.get(cache_key)
                    if aq_snapshot is not None:
                        aq_cached = True
                else:
                    weather_failure = result
                    weather_snapshot = self._stale_weather_cache.get(cache_key)
                    if weather_snapshot is not None:
                        weather_cached = True
                logger.log(
                    logging.WARNING if (aq_snapshot if source == "air_quality" else weather_snapshot) else logging.ERROR,
                    "Telemetry provider refresh failed; resolving its independent cache",
                    extra={
                        "event": "telemetry_provider_cache_hit" if (
                            aq_snapshot if source == "air_quality" else weather_snapshot
                        ) else "telemetry_provider_cache_miss",
                        "provider": "Open-Meteo Air Quality" if source == "air_quality" else "Open-Meteo Weather",
                        "error_type": type(result).__name__,
                    },
                )
            else:
                snapshot = ProviderSnapshot(payload=result, fetched_at=datetime.now(UTC))
                if source == "air_quality":
                    aq_snapshot = snapshot
                    self._air_quality_cache.set(cache_key, snapshot)
                    self._stale_air_quality_cache.set(cache_key, snapshot)
                else:
                    weather_snapshot = snapshot
                    self._weather_cache.set(cache_key, snapshot)
                    self._stale_weather_cache.set(cache_key, snapshot)

        if aq_snapshot is None and weather_snapshot is None:
            if aq_failure is not None and self._is_rate_limit_error(aq_failure):
                raise aq_failure
            if weather_failure is not None and self._is_rate_limit_error(weather_failure):
                raise weather_failure
            if aq_failure is not None:
                raise aq_failure
            if weather_failure is not None:
                raise weather_failure
            raise RuntimeError("No telemetry provider returned data.")

        aq_data = aq_snapshot.payload if aq_snapshot is not None else {}
        weather_data = weather_snapshot.payload if weather_snapshot is not None else {}
        aq_stale = aq_failure is not None and aq_snapshot is not None
        weather_stale = weather_failure is not None and weather_snapshot is not None
        aq_rate_limited = self._is_rate_limit_error(aq_failure)
        weather_rate_limited = self._is_rate_limit_error(weather_failure)
        aq_provenance = self._provider_provenance(
            "Open-Meteo Air Quality", aq_snapshot, data_kind="modeled_estimate",
            is_stale=aq_stale, is_cached=aq_cached, rate_limited=aq_rate_limited,
        )
        weather_provenance = self._provider_provenance(
            "Open-Meteo Weather", weather_snapshot, data_kind="modeled_estimate",
            is_stale=weather_stale, is_cached=weather_cached, rate_limited=weather_rate_limited,
        )
        aq_forecast_provenance = self._provider_provenance(
            "Open-Meteo Air Quality", aq_snapshot, data_kind="forecast",
            is_stale=aq_stale, is_cached=aq_cached, rate_limited=aq_rate_limited,
        )

        report = self._build_report(
            aq_data=aq_data,
            weather_data=weather_data,
            latitude=latitude,
            longitude=longitude,
            timezone=str(aq_data.get("timezone") or weather_data.get("timezone") or timezone),
            location_name=location_name,
            current_provenance=aq_provenance,
            forecast_provenance=aq_forecast_provenance,
            weather_provenance=weather_provenance,
        )
        if (
            aq_snapshot is not None
            and weather_snapshot is not None
            and aq_failure is None
            and weather_failure is None
            and not aq_stale
            and not weather_stale
        ):
            self._telemetry_cache.set(cache_key, report)
        return report

    @staticmethod
    def _is_rate_limit_error(error: BaseException | None) -> bool:
        return bool(
            getattr(error, "details", {}).get("rate_limited", False)
            if error is not None else False
        )

    @staticmethod
    def _provider_provenance(
        provider: str,
        snapshot: ProviderSnapshot | None,
        *,
        data_kind: str,
        is_stale: bool,
        is_cached: bool,
        rate_limited: bool,
    ) -> DataProvenance:
        return DataProvenance(
            provider=provider,
            data_kind=data_kind,
            observed_at=None,
            fetched_at=snapshot.fetched_at if snapshot is not None else None,
            is_available=snapshot is not None,
            is_cached=is_cached,
            is_stale=is_stale,
            rate_limited=rate_limited,
            station_note=(
                "No successful telemetry retrieval is currently available from this provider."
                if snapshot is None
                else "Data supplied by Open-Meteo; current values are modeled estimates and forecast values are model output."
            ),
        )

    def _build_report(
        self,
        *,
        aq_data: dict[str, Any],
        weather_data: dict[str, Any],
        latitude: float,
        longitude: float,
        timezone: str,
        location_name: str,
        current_provenance: DataProvenance,
        forecast_provenance: DataProvenance,
        weather_provenance: DataProvenance,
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
            current_provenance=current_provenance.model_copy(
                update={"observed_at": str(aq_current.get("time")) if aq_current.get("time") else None}
            ),
            forecast_provenance=forecast_provenance.model_copy(
                update={"observed_at": forecast_start}
            ),
            weather_provenance=weather_provenance.model_copy(
                update={"observed_at": str(weather_current.get("time")) if weather_current.get("time") else None}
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
