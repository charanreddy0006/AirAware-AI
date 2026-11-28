"""Mocked integration tests for Open-Meteo geocoding, air-quality, caching, and failures."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.clients.open_meteo import OpenMeteoClient
from app.core.config import Settings
from app.core.exceptions import UpstreamUnavailableError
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
        return_value=httpx.Response(503, text="Service Unavailable")
    )

    app = create_app(settings=settings)
    with TestClient(app) as client:
        response = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "upstream_unavailable"
    assert aq_route.call_count == 3  # 1 initial + 2 retries


@respx.mock
def test_429_retries_after_and_recovers() -> None:
    """A 429 is retried after the provider delay without failing a recoverable request."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(200, json=_sample_aq_payload()),
        ]
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )
    with TestClient(create_app(settings=settings)) as client:
        response = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})
    assert response.status_code == 200
    assert response.json()["current_us_aqi"] == 83
    assert aq_route.call_count == 2


@respx.mock
def test_429_without_cache_returns_retryable_friendly_error() -> None:
    """A missing Retry-After applies the short shared application cooldown once."""
    settings = Settings(OPEN_METEO_429_COOLDOWN_SECONDS=180)
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(429)
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )
    with TestClient(create_app(settings=settings)) as client:
        response = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})
    assert response.status_code == 503
    assert response.headers["retry-after"] == "180"
    assert "rate-limiting" in response.json()["error"]["message"]
    assert response.json()["error"]["details"]["retry_after_seconds"] == 180
    assert response.json()["error"]["details"]["rate_limited"] is True
    assert aq_route.call_count == 1


@respx.mock
def test_long_retry_after_is_preserved_without_sleeping_or_retrying() -> None:
    """An unusually long explicit provider delay is respected and surfaced as metadata."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": "59964"})
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )
    with TestClient(create_app(settings=settings)) as client:
        response = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})
    assert response.status_code == 503
    assert response.headers["retry-after"] == "59964"
    assert response.json()["error"]["details"]["retry_after_seconds"] == 59964
    assert response.json()["error"]["details"]["rate_limited"] is True
    assert aq_route.call_count == 1


def test_retry_after_http_date_is_parsed() -> None:
    """HTTP-date Retry-After values are converted to a non-negative delay."""
    value = format_datetime(datetime.now(UTC) + timedelta(seconds=60), usegmt=True)
    parsed = OpenMeteoClient._parse_retry_after(value)
    assert parsed is not None
    assert 58 <= parsed <= 60


@pytest.mark.parametrize("value", ["180", " 240 "])
def test_retry_after_numeric_seconds_are_parsed(value: str) -> None:
    assert OpenMeteoClient._parse_retry_after(value) == int(value.strip())


@pytest.mark.parametrize("value", [None, "", "later", "1.5", "-20"])
def test_retry_after_missing_or_malformed_value_is_rejected(value: str | None) -> None:
    assert OpenMeteoClient._parse_retry_after(value) is None


@pytest.mark.parametrize("retry_after", ["tomorrow", "1.5", "-1"])
@respx.mock
def test_malformed_retry_after_uses_configured_cooldown(retry_after: str) -> None:
    settings = Settings(OPEN_METEO_429_COOLDOWN_SECONDS=240)
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": retry_after})
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )
    with TestClient(create_app(settings=settings)) as client:
        response = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})
    assert response.status_code == 503
    assert response.headers["retry-after"] == "240"
    assert response.json()["error"]["details"]["rate_limited"] is True
    assert aq_route.call_count == 1


@respx.mock
def test_medium_retry_after_uses_short_application_window() -> None:
    settings = Settings(OPEN_METEO_429_COOLDOWN_SECONDS=180)
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": "120"})
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )
    with TestClient(create_app(settings=settings)) as client:
        response = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})
    assert response.status_code == 503
    assert response.headers["retry-after"] == "180"
    assert aq_route.call_count == 1


@respx.mock
async def test_rate_limit_cooldown_is_shared_across_provider_requests(caplog) -> None:
    settings = Settings(OPEN_METEO_429_COOLDOWN_SECONDS=180)
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(429)
    )
    geo_route = respx.get(settings.OPEN_METEO_GEOCODING_URL).mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    async with httpx.AsyncClient() as http_client:
        client = OpenMeteoClient(http_client, settings)
        with pytest.raises(UpstreamUnavailableError) as first_error:
            await client._get_json(
                settings.OPEN_METEO_AIR_QUALITY_URL, {}, "Open-Meteo Air Quality"
            )
        assert first_error.value.details["retry_after_seconds"] == 180
        with pytest.raises(UpstreamUnavailableError) as second_error:
            await client._get_json(
                settings.OPEN_METEO_GEOCODING_URL, {}, "Open-Meteo Geocoding"
            )
        assert second_error.value.details["rate_limited"] is True
        assert any(
            record.event == "open_meteo_shared_cooldown_block"
            for record in caplog.records
        )
        assert aq_route.call_count == 1
        assert geo_route.call_count == 0


@respx.mock
async def test_transient_backoff_uses_exponential_jitter(monkeypatch) -> None:
    from app.clients import open_meteo

    settings = Settings()
    route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(503),
            httpx.Response(200, json={"ok": True}),
        ]
    )
    delays: list[float] = []

    async def record_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr(open_meteo.random, "uniform", lambda low, _high: low)
    monkeypatch.setattr(open_meteo.asyncio, "sleep", record_sleep)
    async with httpx.AsyncClient() as http_client:
        client = OpenMeteoClient(http_client, settings)
        assert await client._get_json(
            settings.OPEN_METEO_AIR_QUALITY_URL, {}, "Open-Meteo Air Quality"
        ) == {"ok": True}
    assert delays == [0.4, 0.8]
    assert route.call_count == 3


@respx.mock
def test_stale_telemetry_is_returned_with_original_timestamp_on_failure() -> None:
    """Expired telemetry remains useful during an outage and is explicitly marked stale."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_aq_payload()),
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(429, headers={"Retry-After": "0"}),
        ]
    )
    weather_route = respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_weather_payload()),
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(429, headers={"Retry-After": "0"}),
        ]
    )
    app = create_app(settings=settings)
    with TestClient(app) as client:
        first = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})
        original_fetched_at = first.json()["current_provenance"]["fetched_at"]
        app.state.telemetry_cache.clear()  # Exercise the stale-only path deterministically.
        app.state.air_quality_service._air_quality_cache.clear()
        app.state.air_quality_service._weather_cache.clear()
        stale = client.get(
            "/api/air-quality",
            params={"lat": 22.30, "lon": 70.80},
            headers={"Origin": "http://localhost:5173"},
        )
    assert stale.status_code == 200
    data = stale.json()
    assert data["current_provenance"]["is_cached"] is True
    assert data["current_provenance"]["is_stale"] is True
    assert data["forecast_provenance"]["is_stale"] is True
    assert data["current_provenance"]["fetched_at"] == original_fetched_at
    assert stale.headers["x-provider-rate-limited"] == "true"
    assert stale.headers["retry-after"] == "180"
    assert "Retry-After" in stale.headers["access-control-expose-headers"]
    assert "X-Provider-Rate-Limited" in stale.headers["access-control-expose-headers"]
    assert 2 <= aq_route.call_count <= 4
    assert 1 <= weather_route.call_count <= 4


@respx.mock
def test_long_rate_limit_stale_fallback_preserves_data_timestamp_and_retry_after() -> None:
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_aq_payload()),
            httpx.Response(429, headers={"Retry-After": "59964"}),
        ]
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )
    app = create_app(settings=settings)
    with TestClient(app) as client:
        first = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})
        original = first.json()
        app.state.telemetry_cache.clear()
        app.state.air_quality_service._air_quality_cache.clear()
        app.state.air_quality_service._weather_cache.clear()
        stale = client.get("/api/air-quality", params={"lat": 22.30, "lon": 70.80})

    data = stale.json()
    assert stale.status_code == 200
    assert stale.headers["x-provider-rate-limited"] == "true"
    # The endpoint returns the rounded-up remaining cooldown; local test/runtime
    # scheduling can cross the next wall-clock second after the provider response.
    assert 59900 <= int(stale.headers["retry-after"]) <= 59965
    assert data["current_us_aqi"] == original["current_us_aqi"] == 83
    assert data["weather"]["temperature_c"] == original["weather"]["temperature_c"]
    assert data["current_provenance"]["fetched_at"] == original["current_provenance"]["fetched_at"]
    assert data["current_provenance"]["is_stale"] is True
    assert aq_route.call_count == 2


@respx.mock
def test_observed_coordinates_return_503_and_log_rate_limit_cache_miss(caplog) -> None:
    """A provider 429 without a same-key stale entry returns a diagnostic 503."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": "59964"})
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )

    with TestClient(create_app(settings=settings)) as client:
        response = client.get(
            "/api/air-quality",
            params={
                "lat": 22.3666,
                "lon": 70.7954,
                "timezone": "Asia/Kolkata",
                "name": "My Current Location",
            },
        )

    assert response.status_code == 503
    assert response.headers["retry-after"] == "59964"
    assert response.json()["error"]["details"]["rate_limited"] is True
    assert "temporarily rate-limiting" in response.json()["error"]["message"]
    assert aq_route.call_count == 1
    assert any(record.event == "open_meteo_http_429" for record in caplog.records)
    assert any(record.event == "telemetry_provider_cache_miss" for record in caplog.records)
    # Diagnostic records must not contain coordinates, query strings, or provider secrets.
    assert "22.3666" not in caplog.text
    assert "70.7954" not in caplog.text


@respx.mock
def test_health_is_liveness_and_does_not_probe_or_hide_provider_failure() -> None:
    """Health remains process liveness while telemetry independently reports 503."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": "59964"})
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )

    with TestClient(create_app(settings=settings)) as client:
        health = client.get("/api/health")
        telemetry = client.get(
            "/api/air-quality",
            params={
                "lat": 22.3666,
                "lon": 70.7954,
                "timezone": "Asia/Kolkata",
            },
        )

    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert telemetry.status_code == 503
    assert aq_route.call_count == 1


@respx.mock
def test_stale_cache_requires_matching_coordinates_and_timezone(caplog) -> None:
    """An old report with a different timezone key is not returned as a match."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_aq_payload()),
            httpx.Response(429, headers={"Retry-After": "59964"}),
        ]
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_weather_payload()),
            httpx.Response(200, json=_sample_weather_payload()),
        ]
    )

    with TestClient(create_app(settings=settings)) as client:
        first = client.get(
            "/api/air-quality",
            params={"lat": 22.3666, "lon": 70.7954, "timezone": "auto"},
        )
        second = client.get(
            "/api/air-quality",
            params={
                "lat": 22.3666,
                "lon": 70.7954,
                "timezone": "Asia/Kolkata",
                "name": "My Current Location",
            },
        )

    assert first.status_code == 200
    assert second.status_code == 503
    assert aq_route.call_count == 2
    assert any(record.event == "telemetry_provider_cache_miss" for record in caplog.records)


@respx.mock
def test_matching_timezone_stale_entry_is_served_with_original_timestamp() -> None:
    """A same-coordinate, same-timezone stale entry survives a refresh failure."""
    settings = Settings()
    respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_aq_payload()),
            httpx.Response(429, headers={"Retry-After": "59964"}),
        ]
    )
    respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )

    with TestClient(create_app(settings=settings)) as client:
        first = client.get(
            "/api/air-quality",
            params={"lat": 22.3666, "lon": 70.7954, "timezone": "Asia/Kolkata"},
        )
        original_fetched_at = first.json()["current_provenance"]["fetched_at"]
        client.app.state.telemetry_cache.clear()
        client.app.state.air_quality_service._air_quality_cache.clear()
        client.app.state.air_quality_service._weather_cache.clear()
        stale = client.get(
            "/api/air-quality",
            params={
                "lat": 22.3666,
                "lon": 70.7954,
                "timezone": "Asia/Kolkata",
                "name": "My Current Location",
            },
        )

    assert stale.status_code == 200
    data = stale.json()
    assert data["current_provenance"]["is_stale"] is True
    assert data["current_provenance"]["fetched_at"] == original_fetched_at
    assert data["current_us_aqi"] == first.json()["current_us_aqi"]
    assert data["location"]["name"] == "My Current Location"
    assert stale.headers["x-provider-rate-limited"] == "true"


@pytest.mark.parametrize("failed_provider", ["air_quality", "weather"])
@respx.mock
def test_independent_provider_cache_serves_mixed_fresh_and_stale_data(
    failed_provider: str,
) -> None:
    """One provider can refresh while the other retains its last good snapshot."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_aq_payload()),
            httpx.Response(429, headers={"Retry-After": "59964"})
            if failed_provider == "air_quality"
            else httpx.Response(200, json=_sample_aq_payload()),
        ]
    )
    weather_route = respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_weather_payload()),
            httpx.Response(429, headers={"Retry-After": "59964"})
            if failed_provider == "weather"
            else httpx.Response(200, json=_sample_weather_payload()),
        ]
    )
    app = create_app(settings=settings)
    params = {"lat": 22.3666, "lon": 70.7954, "timezone": "Asia/Kolkata"}

    with TestClient(app) as client:
        first = client.get("/api/air-quality", params=params)
        service = client.app.state.air_quality_service
        client.app.state.telemetry_cache.clear()
        if failed_provider == "air_quality":
            service._air_quality_cache.clear()
        else:
            service._weather_cache.clear()
        mixed = client.get("/api/air-quality", params=params)

    assert first.status_code == 200
    assert mixed.status_code == 200
    data = mixed.json()
    assert data["current_us_aqi"] == 83
    assert data["weather"]["temperature_c"] == 21.3
    assert data["current_provenance"]["is_available"] is True
    assert data["weather_provenance"]["is_available"] is True
    assert mixed.headers["x-provider-rate-limited"] == "true"
    if failed_provider == "air_quality":
        assert data["current_provenance"]["is_stale"] is True
        assert data["forecast_provenance"]["is_stale"] is True
        assert (
            data["forecast_provenance"]["fetched_at"]
            == data["current_provenance"]["fetched_at"]
        )
        assert data["weather_provenance"]["is_stale"] is False
        assert client.app.state.telemetry_cache.get(
            "aq:22.3666:70.7954:Asia/Kolkata"
        ) is None
        assert aq_route.call_count == 2
        assert weather_route.call_count == 1
    else:
        assert data["current_provenance"]["is_stale"] is False
        assert data["forecast_provenance"]["is_stale"] is False
        assert data["weather_provenance"]["is_stale"] is True
        assert client.app.state.telemetry_cache.get(
            "aq:22.3666:70.7954:Asia/Kolkata"
        ) is None
        assert aq_route.call_count == 1
        assert weather_route.call_count == 2


@respx.mock
def test_weather_cache_remains_useful_when_aqi_has_no_cached_snapshot() -> None:
    """A cached weather response is returned without inventing missing AQ readings."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_aq_payload()),
            httpx.Response(429, headers={"Retry-After": "59964"}),
        ]
    )
    weather_route = respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )
    app = create_app(settings=settings)
    params = {"lat": 22.3666, "lon": 70.7954, "timezone": "Asia/Kolkata"}

    with TestClient(app) as client:
        first = client.get("/api/air-quality", params=params)
        service = client.app.state.air_quality_service
        client.app.state.telemetry_cache.clear()
        service._air_quality_cache.clear()
        service._stale_air_quality_cache.clear()
        partial = client.get("/api/air-quality", params=params)

    assert first.status_code == 200
    assert partial.status_code == 200
    data = partial.json()
    assert data["current_us_aqi"] is None
    assert data["category"] == "Unavailable"
    assert data["pollutants"]["pm2_5"] is None
    assert data["current_provenance"]["is_available"] is False
    assert data["current_provenance"]["fetched_at"] is None
    assert data["weather"]["temperature_c"] == 21.3
    assert data["weather_provenance"]["is_available"] is True
    assert data["weather_provenance"]["is_cached"] is True
    assert data["weather_provenance"]["fetched_at"] == first.json()["weather_provenance"]["fetched_at"]
    assert partial.headers["x-provider-rate-limited"] == "true"
    assert aq_route.call_count == 2
    assert weather_route.call_count == 1


@respx.mock
def test_missing_aqi_retry_after_cooldown_preserves_stale_weather_provenance() -> None:
    """Partial reports never mask missing-source retries or refresh stale timestamps."""
    settings = Settings()
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_aq_payload()),
            httpx.Response(200, json=_sample_aq_payload()),
        ]
    )
    weather_route = respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_weather_payload()),
            httpx.Response(200, json=_sample_weather_payload()),
        ]
    )
    params = {"lat": 22.3666, "lon": 70.7954, "timezone": "Asia/Kolkata"}
    cache_key = "aq:22.3666:70.7954:Asia/Kolkata"

    with TestClient(create_app(settings=settings)) as client:
        first = client.get("/api/air-quality", params=params)
        service = client.app.state.air_quality_service
        upstream = client.app.state.open_meteo_client
        original_weather_timestamp = first.json()["weather_provenance"]["fetched_at"]

        # Simulate a provider Retry-After cooldown after weather's successful
        # snapshot aged out of the fresh cache. Keep its independent stale copy.
        service._telemetry_cache.clear()
        service._air_quality_cache.clear()
        service._stale_air_quality_cache.clear()
        service._weather_cache.clear()
        upstream._retry_not_before = 1_000_000_000_000.0

        stale_partial = client.get("/api/air-quality", params=params)
        repeated = client.get("/api/air-quality", params=params)

        assert stale_partial.status_code == repeated.status_code == 200
        for response in (stale_partial, repeated):
            payload = response.json()
            assert payload["current_us_aqi"] is None
            assert payload["category"] == "Unavailable"
            assert payload["pollutants"]["pm2_5"] is None
            assert payload["current_provenance"]["is_available"] is False
            assert payload["weather"]["temperature_c"] == 21.3
            assert payload["weather_provenance"]["is_stale"] is True
            assert payload["weather_provenance"]["fetched_at"] == original_weather_timestamp
            assert payload["forecast_provenance"]["is_stale"] is False
            assert payload["forecast_provenance"]["is_available"] is False
            assert client.app.state.telemetry_cache.get(cache_key) is None

        assert aq_route.call_count == weather_route.call_count == 1

        # After the shared cooldown expires, the missing source is fetched again.
        upstream._retry_not_before = 0.0
        refreshed = client.get("/api/air-quality", params=params)

    assert refreshed.status_code == 200
    refreshed_data = refreshed.json()
    assert refreshed_data["current_us_aqi"] == 83
    assert refreshed_data["pollutants"]["pm2_5"] == 24.7
    assert refreshed_data["current_provenance"]["is_stale"] is False
    assert refreshed_data["weather_provenance"]["is_stale"] is False
    assert aq_route.call_count == weather_route.call_count == 2
    assert client.app.state.telemetry_cache.get(cache_key) is not None


@respx.mock
def test_expired_fresh_cache_uses_long_lived_stale_provider_snapshots() -> None:
    """Expired fast caches fall back to 24-hour source caches during a 429."""
    settings = Settings(TELEMETRY_CACHE_TTL_SECONDS=0)
    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=[
            httpx.Response(200, json=_sample_aq_payload()),
            httpx.Response(429, headers={"Retry-After": "59964"}),
        ]
    )
    weather_route = respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        return_value=httpx.Response(200, json=_sample_weather_payload())
    )
    params = {"lat": 22.3666, "lon": 70.7954, "timezone": "Asia/Kolkata"}

    with TestClient(create_app(settings=settings)) as client:
        first = client.get("/api/air-quality", params=params)
        stale = client.get("/api/air-quality", params=params)

    assert first.status_code == 200
    assert stale.status_code == 200
    assert stale.json()["current_us_aqi"] == first.json()["current_us_aqi"] == 83
    assert stale.json()["current_provenance"]["fetched_at"] == first.json()["current_provenance"]["fetched_at"]
    assert stale.json()["current_provenance"]["is_stale"] is True
    assert aq_route.call_count == 2
    assert weather_route.call_count == 1


@respx.mock
def test_concurrent_identical_dashboard_requests_share_upstream_calls() -> None:
    """Identical requests in flight are coalesced to one AQ and one weather request."""
    settings = Settings()

    async def delayed_aq(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.05)
        return httpx.Response(200, json=_sample_aq_payload())

    async def delayed_weather(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.05)
        return httpx.Response(200, json=_sample_weather_payload())

    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(side_effect=delayed_aq)
    weather_route = respx.get(settings.OPEN_METEO_WEATHER_URL).mock(side_effect=delayed_weather)
    with TestClient(create_app(settings=settings)) as client, ThreadPoolExecutor(
        max_workers=4
    ) as pool:
        responses = list(
            pool.map(
                lambda _: client.get(
                    "/api/air-quality", params={"lat": 22.30, "lon": 70.80}
                ),
                range(4),
            )
        )
    assert all(response.status_code == 200 for response in responses)
    assert aq_route.call_count == 1
    assert weather_route.call_count == 1


@respx.mock
def test_upstream_concurrency_is_bounded_across_locations() -> None:
    """Separate dashboard loads cannot exceed the shared Open-Meteo request limit."""
    settings = Settings()
    active = 0
    peak_active = 0

    async def delayed_response(payload: dict) -> httpx.Response:
        nonlocal active, peak_active
        active += 1
        peak_active = max(peak_active, active)
        await asyncio.sleep(0.04)
        active -= 1
        return httpx.Response(200, json=payload)

    aq_route = respx.get(settings.OPEN_METEO_AIR_QUALITY_URL).mock(
        side_effect=lambda _: delayed_response(_sample_aq_payload())
    )
    weather_route = respx.get(settings.OPEN_METEO_WEATHER_URL).mock(
        side_effect=lambda _: delayed_response(_sample_weather_payload())
    )
    with TestClient(create_app(settings=settings)) as client, ThreadPoolExecutor(
        max_workers=5
    ) as pool:
        responses = list(
            pool.map(
                lambda index: client.get(
                    "/api/air-quality",
                    params={"lat": 20.0 + index, "lon": 70.0 + index},
                ),
                range(5),
            )
        )
    assert all(response.status_code == 200 for response in responses)
    assert aq_route.call_count == 5
    assert weather_route.call_count == 5
    assert 1 < peak_active <= 4
