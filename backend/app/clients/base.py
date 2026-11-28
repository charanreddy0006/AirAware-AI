"""Abstract provider protocols for modular telemetry, station, and persistence extensions."""

from typing import Protocol

from app.schemas.air_quality import LocationResult


class GeocodingProvider(Protocol):
    """Contract for resolving location search strings into coordinates."""

    async def search_locations(self, query: str, count: int = 6) -> list[LocationResult]:
        """Search matching cities or districts for a query string."""
        ...


class AirQualityProvider(Protocol):
    """Contract for fetching independent air-quality and weather payloads."""

    async def fetch_air_quality_payload(
        self,
        latitude: float,
        longitude: float,
        timezone: str = "auto",
    ) -> dict:
        """Fetch raw modeled air-quality telemetry for coordinates."""
        ...

    async def fetch_weather_payload(
        self,
        latitude: float,
        longitude: float,
        timezone: str = "auto",
    ) -> dict:
        """Fetch raw weather telemetry for coordinates."""
        ...
