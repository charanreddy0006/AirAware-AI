"""Async Open-Meteo client for Geocoding, Air Quality, and Weather APIs."""

import asyncio
from typing import Any

import httpx

from app.core.config import Settings
from app.core.exceptions import UpstreamUnavailableError
from app.schemas.air_quality import LocationResult

_AIR_QUALITY_VARS = (
    "pm2_5,pm10,nitrogen_dioxide,sulphur_dioxide,ozone,carbon_monoxide,us_aqi,european_aqi"
)

_WEATHER_CURRENT_VARS = (
    "temperature_2m,relative_humidity_2m,wind_speed_10m,"
    "wind_direction_10m,surface_pressure,precipitation"
)

_WEATHER_HOURLY_VARS = (
    "temperature_2m,relative_humidity_2m,wind_speed_10m,"
    "wind_direction_10m,boundary_layer_height,precipitation"
)

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class OpenMeteoClient:
    """Async client with bounded retries and timeouts for Open-Meteo APIs."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        settings: Settings,
        max_retries: int = 2,
    ) -> None:
        self._http = http_client
        self._settings = settings
        self._max_retries = max_retries

    async def _get_json(self, url: str, params: dict[str, Any], provider: str) -> dict[str, Any]:
        """Perform an async GET request with bounded retries on transient failures."""
        last_error: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                response = await self._http.get(url, params=params)
                if response.status_code in _RETRYABLE_STATUS_CODES:
                    raise httpx.HTTPStatusError(
                        f"Transient upstream status {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise UpstreamUnavailableError(
                        provider,
                        f"{provider} returned an unexpected non-object response.",
                    )
                if payload.get("error") is True:
                    reason = str(payload.get("reason") or "The upstream provider rejected the request.")
                    raise UpstreamUnavailableError(provider, f"{provider}: {reason}")
                return payload
            except UpstreamUnavailableError:
                raise
            except (httpx.TimeoutException, httpx.ConnectError, httpx.HTTPStatusError) as exc:
                last_error = exc
                if (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code not in _RETRYABLE_STATUS_CODES
                ):
                    break
                if attempt < self._max_retries:
                    await asyncio.sleep(0.25 * (2**attempt))
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                break

        raise UpstreamUnavailableError(
            provider,
            f"Unable to retrieve live data from {provider}: {last_error}",
        )

    async def search_locations(self, query: str, count: int = 6) -> list[LocationResult]:
        """Query Open-Meteo Geocoding API and normalize matching cities."""
        payload = await self._get_json(
            self._settings.OPEN_METEO_GEOCODING_URL,
            params={
                "name": query,
                "count": count,
                "language": "en",
                "format": "json",
            },
            provider="Open-Meteo Geocoding",
        )
        raw_results = payload.get("results") or []
        locations: list[LocationResult] = []
        for item in raw_results:
            if not isinstance(item, dict):
                continue
            lat = item.get("latitude")
            lon = item.get("longitude")
            name = item.get("name")
            if lat is None or lon is None or not name:
                continue
            locations.append(
                LocationResult(
                    name=str(name),
                    latitude=float(lat),
                    longitude=float(lon),
                    country=str(item["country"]) if item.get("country") else None,
                    admin1=str(item["admin1"]) if item.get("admin1") else None,
                    timezone=str(item.get("timezone") or "auto"),
                )
            )
        return locations

    async def fetch_air_quality_and_weather(
        self,
        latitude: float,
        longitude: float,
        timezone: str = "auto",
    ) -> dict[str, Any]:
        """Fetch Open-Meteo Air Quality and Weather 48-hour payloads concurrently."""
        aq_params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": _AIR_QUALITY_VARS,
            "hourly": _AIR_QUALITY_VARS,
            "forecast_hours": 48,
            "timezone": timezone,
        }
        weather_params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": _WEATHER_CURRENT_VARS,
            "hourly": _WEATHER_HOURLY_VARS,
            "forecast_hours": 48,
            "timezone": timezone,
        }

        aq_payload, weather_payload = await asyncio.gather(
            self._get_json(
                self._settings.OPEN_METEO_AIR_QUALITY_URL,
                params=aq_params,
                provider="Open-Meteo Air Quality",
            ),
            self._get_json(
                self._settings.OPEN_METEO_WEATHER_URL,
                params=weather_params,
                provider="Open-Meteo Weather",
            ),
        )
        return {"air_quality": aq_payload, "weather": weather_payload}
