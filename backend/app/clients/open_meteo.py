"""Async Open-Meteo client for Geocoding, Air Quality, and Weather APIs."""

import asyncio
import math
import random
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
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
        self._request_semaphore = asyncio.Semaphore(4)
        self._backoff_lock = asyncio.Lock()
        self._retry_not_before = 0.0

    async def _get_json(self, url: str, params: dict[str, Any], provider: str) -> dict[str, Any]:
        """Perform an async GET request with bounded retries on transient failures."""
        retry_after_seconds: int | None = None

        for attempt in range(self._max_retries + 1):
            try:
                async with self._request_semaphore:
                    await self._check_shared_cooldown(provider)
                    response = await self._http.get(url, params=params)
                if response.status_code in _RETRYABLE_STATUS_CODES:
                    if response.status_code == 429:
                        retry_after_seconds = self._parse_retry_after(
                            response.headers.get("Retry-After")
                        )
                        await self._set_shared_cooldown(
                            retry_after_seconds if retry_after_seconds is not None else 1
                        )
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
                if (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code not in _RETRYABLE_STATUS_CODES
                ):
                    break
                if retry_after_seconds is not None and retry_after_seconds > 2:
                    # Return promptly for long provider delays; the caller gets an explicit
                    # Retry-After header instead of holding a request open for minutes.
                    break
                if attempt < self._max_retries:
                    backoff = min(8.0, 0.5 * (2**attempt)) * random.uniform(0.8, 1.2)
                    delay = max(backoff, float(retry_after_seconds or 0))
                    if retry_after_seconds is not None:
                        delay += random.uniform(0.1, 0.5)
                    await asyncio.sleep(delay)
            except (httpx.HTTPError, ValueError):
                break

        delay = retry_after_seconds or 2
        raise UpstreamUnavailableError(
            provider,
            f"{provider} is temporarily unavailable. Please retry in about {delay} seconds.",
            retry_after_seconds=delay,
        )

    @staticmethod
    def _parse_retry_after(value: str | None) -> int | None:
        """Parse Retry-After as seconds or an HTTP date, avoiding negative delays."""
        if not value:
            return None
        try:
            return max(0, int(float(value)))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=UTC)
                return max(0, int((retry_at - datetime.now(UTC)).total_seconds()))
            except (TypeError, ValueError, OverflowError):
                return None

    async def _set_shared_cooldown(self, delay_seconds: int) -> None:
        """Share a provider cooldown so queued requests do not immediately retry together."""
        async with self._backoff_lock:
            self._retry_not_before = max(
                self._retry_not_before,
                time.monotonic() + max(0, delay_seconds),
            )

    async def _check_shared_cooldown(self, provider: str) -> None:
        async with self._backoff_lock:
            delay = self._retry_not_before - time.monotonic()
        if delay > 0:
            remaining = math.ceil(delay)
            raise UpstreamUnavailableError(
                provider,
                f"Open-Meteo is temporarily rate-limited. Please retry in about {remaining} seconds.",
                retry_after_seconds=remaining,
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

        tasks = (
            asyncio.create_task(
                self._get_json(
                    self._settings.OPEN_METEO_AIR_QUALITY_URL,
                    params=aq_params,
                    provider="Open-Meteo Air Quality",
                )
            ),
            asyncio.create_task(
                self._get_json(
                    self._settings.OPEN_METEO_WEATHER_URL,
                    params=weather_params,
                    provider="Open-Meteo Weather",
                )
            ),
        )
        try:
            aq_payload, weather_payload = await asyncio.gather(*tasks)
        except BaseException:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise
        return {"air_quality": aq_payload, "weather": weather_payload}
