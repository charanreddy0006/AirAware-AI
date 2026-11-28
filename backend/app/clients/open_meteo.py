"""Async Open-Meteo client for Geocoding, Air Quality, and Weather APIs."""

import asyncio
import logging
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
_SHORT_RETRY_AFTER_SECONDS = 2
logger = logging.getLogger(__name__)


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
        retry_delay_seconds: float | None = None
        rate_limited = False

        for attempt in range(self._max_retries + 1):
            try:
                async with self._request_semaphore:
                    await self._check_shared_cooldown(provider)
                    response = await self._http.get(url, params=params)
                if response.status_code in _RETRYABLE_STATUS_CODES:
                    if response.status_code == 429:
                        rate_limited = True
                        retry_after_seconds = self._parse_retry_after(
                            response.headers.get("Retry-After")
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
                is_rate_limit = (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code == 429
                )
                if is_rate_limit:
                    logger.warning(
                        "Open-Meteo returned HTTP 429",
                        extra={
                            "event": "open_meteo_http_429",
                            "provider": provider,
                            "retry_after_seconds": retry_after_seconds,
                        },
                    )
                    application_window = self._settings.OPEN_METEO_429_COOLDOWN_SECONDS
                    if retry_after_seconds is None:
                        # A missing/malformed provider delay is handled conservatively. Avoid
                        # immediate repeated requests and apply the configurable short window.
                        retry_delay_seconds = float(application_window)
                        await self._set_shared_cooldown(retry_delay_seconds)
                        break

                    if retry_after_seconds > _SHORT_RETRY_AFTER_SECONDS:
                        # Never sleep for a provider-specified long delay inside a request.
                        # Preserve unusually long values; otherwise use the app's short window.
                        retry_delay_seconds = (
                            float(retry_after_seconds)
                            if retry_after_seconds > application_window
                            else float(max(retry_after_seconds, application_window))
                        )
                        await self._set_shared_cooldown(retry_delay_seconds)
                        break

                    if attempt >= self._max_retries:
                        # Exhausted a short Retry-After; impose the application window so
                        # manual refreshes cannot form a rapid retry loop.
                        retry_delay_seconds = float(
                            max(retry_after_seconds, application_window)
                        )
                        await self._set_shared_cooldown(retry_delay_seconds)
                        break

                    backoff = min(8.0, 0.5 * (2**attempt)) * random.uniform(0.8, 1.2)
                    retry_delay_seconds = max(float(retry_after_seconds), backoff)
                    await self._set_shared_cooldown(retry_delay_seconds)
                    await asyncio.sleep(retry_delay_seconds + 0.01)
                    continue

                if attempt < self._max_retries:
                    backoff = min(8.0, 0.5 * (2**attempt)) * random.uniform(0.8, 1.2)
                    await asyncio.sleep(backoff)
            except (httpx.HTTPError, ValueError):
                break

        if rate_limited:
            delay = math.ceil(
                retry_delay_seconds
                if retry_delay_seconds is not None
                else max(
                    float(retry_after_seconds or 0),
                    float(self._settings.OPEN_METEO_429_COOLDOWN_SECONDS),
                )
            )
            raise UpstreamUnavailableError(
                provider,
                f"{provider} is temporarily rate-limiting environmental data requests.",
                retry_after_seconds=delay,
                rate_limited=True,
            )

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
            parsed_seconds = int(value.strip())
            return parsed_seconds if parsed_seconds >= 0 else None
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=UTC)
                return max(0, math.ceil((retry_at - datetime.now(UTC)).total_seconds()))
            except (TypeError, ValueError, OverflowError, IndexError):
                return None

    async def _set_shared_cooldown(self, delay_seconds: float) -> None:
        """Share a provider cooldown so queued requests do not immediately retry together."""
        async with self._backoff_lock:
            self._retry_not_before = max(
                self._retry_not_before,
                time.monotonic() + max(0, delay_seconds),
            )

    async def cooldown_remaining_seconds(self) -> int | None:
        """Return the shared provider cooldown remaining, rounded up for Retry-After."""
        async with self._backoff_lock:
            delay = self._retry_not_before - time.monotonic()
        return math.ceil(delay) if delay > 0 else None

    async def _check_shared_cooldown(self, provider: str) -> None:
        while True:
            async with self._backoff_lock:
                delay = self._retry_not_before - time.monotonic()
            if delay <= 0:
                return
            if delay <= _SHORT_RETRY_AFTER_SECONDS:
                # Brief backoffs coordinate already-related AQ/weather requests without
                # failing the whole dashboard fetch. Recheck in case another 429 extended it.
                await asyncio.sleep(delay + 0.01)
                continue
            remaining = math.ceil(delay)
            logger.warning(
                "Open-Meteo request blocked by shared cooldown",
                extra={
                    "event": "open_meteo_shared_cooldown_block",
                    "provider": provider,
                    "retry_after_seconds": remaining,
                },
            )
            raise UpstreamUnavailableError(
                provider,
                "Open-Meteo is temporarily rate-limiting environmental data requests.",
                retry_after_seconds=remaining,
                rate_limited=True,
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
        tasks = (
            asyncio.create_task(
                self.fetch_air_quality_payload(latitude, longitude, timezone)
            ),
            asyncio.create_task(self.fetch_weather_payload(latitude, longitude, timezone)),
        )
        try:
            aq_payload, weather_payload = await asyncio.gather(*tasks)
        except BaseException:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise
        return {"air_quality": aq_payload, "weather": weather_payload}

    async def fetch_air_quality_payload(
        self,
        latitude: float,
        longitude: float,
        timezone: str = "auto",
    ) -> dict[str, Any]:
        """Fetch only Open-Meteo modeled air-quality data."""
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": _AIR_QUALITY_VARS,
            "hourly": _AIR_QUALITY_VARS,
            "forecast_hours": 48,
            "timezone": timezone,
        }
        return await self._get_json(
            self._settings.OPEN_METEO_AIR_QUALITY_URL,
            params=params,
            provider="Open-Meteo Air Quality",
        )

    async def fetch_weather_payload(
        self,
        latitude: float,
        longitude: float,
        timezone: str = "auto",
    ) -> dict[str, Any]:
        """Fetch only Open-Meteo weather and dispersion data."""
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": _WEATHER_CURRENT_VARS,
            "hourly": _WEATHER_HOURLY_VARS,
            "forecast_hours": 48,
            "timezone": timezone,
        }
        return await self._get_json(
            self._settings.OPEN_METEO_WEATHER_URL,
            params=params,
            provider="Open-Meteo Weather",
        )
