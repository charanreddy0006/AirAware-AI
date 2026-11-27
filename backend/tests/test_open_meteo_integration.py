"""Mocked integration tests for Open-Meteo geocoding, air-quality, caching, and failures."""

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _sample_aq_payload(*, missing_some_pollutants: bool = False) -> dict:
    return {
        "latitude": 22.3,
        "longitude": 70.8,
        "timezone": "Asia/Kolkata",
        "current": {
            "time": "2026-11-27T08:30",
            "pm2_5": None if missing_some_pollutants else 24.7,
            "pm10": 25.8,
            "nitrogen_dioxide": 17.3,
            "sulphur_dioxide": None if missing_some_pollutants else 8.4,
            "ozone": 80.0,
            "carbon_monoxide": 335.0,
            "us_aqi": None if missing_some_pollutants else 83,
            "european_aqi": 46,
        },
        "hourly": {
            "time": [
                "2026-11-27T08:00",
                "2026-11-27T09:00",
                "2026-11-27T10:00",
                "2026-11-27T11:00",
            ],
            "pm2_5": [24.7, 21.0, 14.2, 13.5],
            "pm10": [25.8, 22.4, 16.0, 15.1],
            "nitrogen_dioxide": [17.3, 15.0, 11.2, 10.4],
            "sulphur_dioxide": [8.4, 7.2, 6.0, 5.5],
            "ozone": [80.0, 82.0, 85.0, 88.0],
            "carbon_monoxide": [335.0, 310.0, 260.0, 250.0],
            "us_aqi": [83, 75, 56, 54],
            "european_aqi": [46, 42, 35, 33],
        },
    }


def _sample_weather_payload() -> dict:
    return {
        "latitude": 22.3,
        "longitude": 70.8,
        "timezone": "Asia/Kolkata",
        "current": {
            "time": "2026-11-27T08:30",
            "temperature_2m": 21.3,
            "relative_humidity_2m": 40.0,
            "wind_speed_10m": 5.2,
            "wind_direction_10m": 64.0,
            "surface_pressure": 1003.5,
            "precipitation": 0.0,
        },
        "hourly": {
            "time": [
                "2026-11-27T08:00",
                "2026-11-27T09:00",
                "2026-11-27T10:00",
                "2026-11-27T11:00",
            ],
            "temperature_2m": [21.3, 22.8, 25.0, 26.5],
            "relative_humidity_2m": [40.0, 38.0, 33.0, 30.0],
            "wind_speed_10m": [5.2, 6.8, 10.5, 13.0],
            "wind_direction_10m": [64.0, 70.0, 75.0, 80.0],
            "boundary_layer_height": [120.0, 280.0, 620.0, 1050.0],
            "precipitation": [0.0, 0.0, 0.0, 0.0],
        },
    }


@respx.mock
def test_geocoding_search_and_validation() -> None:
    """Verify /api/locations/search parses Open-Meteo geocoding and rejects invalid queries."""
    settings = Settings()
    respx.get(settings.OPEN_METEO_GEOCODING_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "name": "Rajkot",
                        "latitude": 22.29161,
                        "longitude": 70.79322,
                        "country": "India",
                        "admin1": "Gujarat",
                        "timezone": "Asia/Kolkata",
                    }
                ]
            },
        )
    )

    app = create_app(settings=settings)
    with TestClient(app) as client:
        ok = client.get("/api/locations/search", params={"q": "Rajkot"})
        assert ok.status_code == 200
        body = ok.json()
        assert body["query"] == "Rajkot"
        assert len(body["results"]) == 1
        assert body["results"][0]["country"] == "India"
        assert body["results"][0]["timezone"] == "Asia/Kolkata"

        empty_query = client.get("/api/locations/search", params={"q": "   "})
        assert empty_query.status_code == 422

        short_query = client.get("/api/locations/search", params={"q": "a"})
        assert short_query.status_code == 422


@pytest.mark.parametrize("city", ["Rajkot", "Tirupati", "Delhi", "Mumbai"])
@respx.mock
def test_supported_city_search_queries_are_forwarded(city: str) -> None:
    """Verify search accepts common Indian city queries without client-side city data."""
    settings = Settings()
    geocoder = respx.get(settings.OPEN_METEO_GEOCODING_URL).mock(
        return_value=httpx.Response(200, json={"results": [{
            "name": city, "latitude": 13.6, "longitude": 79.4,
            "country": "India", "admin1": "Andhra Pradesh", "timezone": "Asia/Kolkata",
        }]})
    )
    with TestClient(create_app(settings=settings)) as client:
        response = client.get("/api/locations/search", params={"q": city})
    assert response.status_code == 200
    assert response.json()["results"][0]["name"] == city
    assert geocoder.calls[0].request.url.params["name"] == city


@respx.mock
def test_geocoding_provider_error_is_reported() -> None:
    settings = Settings()
    respx.get(settings.OPEN_METEO_GEOCODING_URL).mock(
        return_value=httpx.Response(200, json={"error": True, "reason": "Invalid query"})
    )
    with TestClient(create_app(settings=settings)) as client:
        response = client.get("/api/locations/search", params={"q": "Tirupati"})
    assert response.status_code == 503
    assert "Invalid query" in response.json()["error"]["message"]


@respx.mock
def test_air_quality_parsing_and_15_min_cache() -> None:
    """Verify /api/air-quality combines AQ+weather, distinguishes data kinds, and caches hits."""
    settings = Settings(TELEMETRY_CACHE_TTL_SECONDS=900)
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(200, json=_sample_aq_payload())
    )
    weather_route = respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )

    app = create_app(settings=settings)
    with TestClient(app) as client:
        first = client.get(
            "/api/air-quality",
            params={"lat": 22.30, "lon": 70.80, "timezone": "Asia/Kolkata", "name": "Rajkot"},
        )
        assert first.status_code == 200
        data = first.json()

        assert data["location"]["name"] == "Rajkot"
        assert data["current_us_aqi"] == 83
        assert data["category"] == "Moderate"
        assert data["severity"] == "moderate"
        assert data["dominant_pollutant"] == "PM2.5"
        assert data["weather"]["boundary_layer_height_m"] == 120.0
        assert data["stagnation_risk"]["risk_level"] == "high"
        assert data["current_provenance"]["data_kind"] == "modeled_estimate"
        assert data["current_provenance"]["is_cached"] is False
        assert data["forecast_provenance"]["data_kind"] == "forecast"
        assert len(data["hourly_forecast"]) == 4
        assert len(data["clean_air_windows"]) >= 1

        # Second call within TTL must hit cache and NOT trigger upstream requests
        second = client.get(
            "/api/air-quality",
            params={"lat": 22.30, "lon": 70.80, "timezone": "Asia/Kolkata", "name": "Rajkot"},
        )
        assert second.status_code == 200
        assert second.json()["current_provenance"]["is_cached"] is True
        assert aq_route.call_count == 1
        assert weather_route.call_count == 1


@respx.mock
def test_nearby_coordinates_keep_separate_cache_entries() -> None:
    """Avoid returning a nearby coordinate's telemetry from a coarse rounded cache key."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(200, json=_sample_aq_payload())
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )
    with TestClient(create_app(settings=settings)) as client:
        first = client.get("/api/air-quality", params={"lat": 22.301, "lon": 70.801})
        second = client.get("/api/air-quality", params={"lat": 22.304, "lon": 70.804})
    assert first.status_code == second.status_code == 200
    assert first.json()["current_provenance"]["is_cached"] is False
    assert second.json()["current_provenance"]["is_cached"] is False
    assert aq_route.call_count == 2


@respx.mock
def test_missing_pollutants_are_preserved_as_null() -> None:
    """Verify missing upstream AQI and pollutant values remain null and are never fabricated."""
    settings = Settings()
    respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(200, json=_sample_aq_payload(missing_some_pollutants=True))
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )

    app = create_app(settings=settings)
    with TestClient(app) as client:
        response = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})

    assert response.status_code == 200
    data = response.json()
    assert data["current_us_aqi"] is None
    assert data["category"] == "Unavailable"
    assert data["severity"] == "unavailable"
    assert data["pollutants"]["pm2_5"] is None
    assert data["pollutants"]["sulphur_dioxide"] is None
    assert data["pollutants"]["pm10"] == 25.8


@respx.mock
def test_upstream_failure_returns_503_without_fabricating_data() -> None:
    """Verify upstream 503/timeout failures return structured 503 error after bounded retries."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(503, text="Service Unavailable")
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )

    app = create_app(settings=settings)
    with TestClient(app) as client:
        response = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "upstream_unavailable"
    assert aq_route.call_count == 3  # 1 initial + 2 retries
