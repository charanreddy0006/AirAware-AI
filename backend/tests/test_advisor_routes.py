"""AI endpoints stay available as well-described configuration errors without credentials."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api.routes.advisor import _advisor_telemetry, _requested_city, _resolve_chat_report
from app.core.config import Settings
from app.core.exceptions import AirAwareError, UpstreamUnavailableError
from app.main import create_app
from app.schemas.ai import AdvisorLocationRequest


@pytest.mark.parametrize("path", ["routine", "indoor", "explain", "chat"])
def test_advisor_route_reports_missing_key_without_crashing(path: str) -> None:
    app = create_app(settings=Settings(GEMINI_API_KEY=""))
    body = {
        "latitude": 22.3,
        "longitude": 70.8,
        "location_name": "Rajkot",
        "timezone": "Asia/Kolkata",
        "profile": {},
    }
    if path == "chat":
        body["question"] = "What does today's air mean?"
    with TestClient(app) as client:
        response = client.post(f"/api/advisor/{path}", json=body)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ai_not_configured"
    assert "GEMINI_API_KEY" in response.json()["error"]["message"]


@pytest.mark.asyncio
async def test_advisor_telemetry_fallback_is_null_and_has_provider_provenance() -> None:
    class UnavailableTelemetry:
        async def get_air_quality_report(self, **kwargs):
            raise UpstreamUnavailableError(
                "Open-Meteo Air Quality",
                "Open-Meteo is temporarily rate-limiting environmental data requests.",
                retry_after_seconds=59964,
                rate_limited=True,
            )

    report = await _advisor_telemetry(
        AdvisorLocationRequest(
            latitude=22.3,
            longitude=70.8,
            location_name="Rajkot",
            timezone="Asia/Kolkata",
        ),
        UnavailableTelemetry(),
    )

    assert report.location.name == "Rajkot"
    assert report.current_us_aqi is None
    assert report.category == "Unavailable"
    assert report.pollutants.pm2_5 is None
    assert report.current_provenance.is_available is False
    assert report.current_provenance.fetched_at is None
    assert report.current_provenance.rate_limited is True
    assert report.weather.temperature_c is None
    assert report.weather_provenance is not None
    assert report.weather_provenance.is_available is False


def test_chat_location_parser_handles_ordinary_city_questions_and_non_location_phrases() -> None:
    assert _requested_city("Can you tell me the air quality of Rajkot?") == "Rajkot"
    assert _requested_city("What is the air quality in Delhi today?") == "Delhi"
    assert _requested_city("What should I do for children in Mumbai?") == "Mumbai"
    assert _requested_city("What is a good time for outdoor exercise in Rajkot?") == "Rajkot"
    assert _requested_city("What precautions should my family take today?") is None


@pytest.mark.asyncio
async def test_chat_uses_geocoded_telemetry_when_question_names_another_city() -> None:
    chosen_report = SimpleNamespace(location=SimpleNamespace(name="Rajkot"))
    delhi = SimpleNamespace(name="Delhi", latitude=28.6, longitude=77.2, timezone="Asia/Kolkata")

    class TelemetryStub:
        async def search_locations(self, query: str, count: int):
            assert query == "Delhi"
            assert count == 6
            return SimpleNamespace(results=[delhi])

        async def get_air_quality_report(self, **kwargs):
            assert kwargs == {"latitude": 28.6, "longitude": 77.2, "timezone": "Asia/Kolkata", "location_name": "Delhi"}
            return SimpleNamespace(location=SimpleNamespace(name="Delhi"))

    report = await _resolve_chat_report("What is the air quality in Delhi?", chosen_report, TelemetryStub())
    assert report.location.name == "Delhi"


@pytest.mark.asyncio
async def test_chat_does_not_fall_back_to_selected_city_when_target_city_is_unmatched() -> None:
    chosen_report = SimpleNamespace(location=SimpleNamespace(name="Rajkot"))

    class TelemetryStub:
        async def search_locations(self, query: str, count: int):
            return SimpleNamespace(results=[])

    with pytest.raises(AirAwareError) as error:
        await _resolve_chat_report("What is the air quality in Nowhere City?", chosen_report, TelemetryStub())
    assert error.value.code == "chat_location_unresolved"
