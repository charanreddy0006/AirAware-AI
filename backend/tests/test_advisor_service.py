"""Gemini adapter tests use a fake SDK transport; no live data or API key is required."""

import json
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.core.exceptions import AIConfigurationError, AIRateLimitError, AirAwareError
from app.schemas.ai import AdvisorChatRequest, DailyRoutineResponse
from app.schemas.air_quality import (
    AirQualityReport,
    AtmosphericStagnationRisk,
    LocationResult,
    PollutantReadings,
    WeatherSnapshot,
)
from app.schemas.common import DataProvenance
from app.schemas.profile import HouseholdProfile
from app.services.advisor_service import GeminiAdvisorService


def _report() -> AirQualityReport:
    provenance = DataProvenance(
        provider="Open-Meteo",
        data_kind="modeled_estimate",
        observed_at="2026-11-27T08:00",
        fetched_at="2026-11-27T03:00:00Z",
        station_note="Modeled outdoor telemetry.",
    )
    return AirQualityReport(
        location=LocationResult(name="Rajkot", latitude=22.3, longitude=70.8, timezone="Asia/Kolkata"),
        current_us_aqi=83,
        current_european_aqi=46,
        category="Moderate",
        severity="moderate",
        dominant_pollutant="PM2.5",
        pollutants=PollutantReadings(pm2_5=24.7, pm10=25.8, nitrogen_dioxide=17.3,
                                    sulphur_dioxide=8.4, ozone=80.0, carbon_monoxide=335.0),
        weather=WeatherSnapshot(temperature_c=21.3, relative_humidity_pct=40, wind_speed_kmh=5.2,
                                wind_direction_deg=64, surface_pressure_hpa=1003.5,
                                boundary_layer_height_m=120, precipitation_mm=0),
        stagnation_risk=AtmosphericStagnationRisk(risk_level="high", summary="Weak dispersion.", factors=[]),
        clean_air_windows=[],
        hourly_forecast=[],
        current_provenance=provenance,
        forecast_provenance=provenance.model_copy(update={"data_kind": "forecast"}),
    )


def _routine_payload() -> dict:
    return {
        "headline": "A measured pace for today",
        "best_outdoor_window_summary": "Use the supplied forecast windows as relative comparisons.",
        "schedule": [
            {"time_window": name, "activity": f"{name} plan", "emission_saving_tip": "Choose a lower-emission route.",
             "exposure_precaution": "Adjust outdoor time to the supplied forecast.", "priority": "medium"}
            for name in ("Morning", "Afternoon", "Evening")
        ],
        "commute_and_energy_tips": ["Avoid unnecessary idling."],
        "grounded_metrics_used": [],
        "disclaimer": "",
    }


class FakeAsyncModels:
    def __init__(self, content: dict | Exception):
        self.content = content
        self.calls: list[dict] = []

    async def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.content, Exception):
            raise self.content
        return SimpleNamespace(text=json.dumps(self.content))


class FakeClient:
    def __init__(self, content: dict | Exception):
        self.models = FakeAsyncModels(content)
        self.aio = SimpleNamespace(models=self.models)


@pytest.mark.asyncio
async def test_configured_key_uses_async_structured_model_and_caches_result() -> None:
    client = FakeClient(_routine_payload())
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="gemini-test"), client=client)
    profile = HouseholdProfile(sensitivities=["children"])

    first = await service.daily_routine(_report(), profile)
    second = await service.daily_routine(_report(), profile)

    assert isinstance(first, DailyRoutineResponse)
    assert first.model_used == "gemini-test"
    assert first.is_cached is False
    assert second.is_cached is True
    assert len(client.models.calls) == 1
    call = client.models.calls[0]
    assert call["model"] == "gemini-test"
    assert call["config"].response_mime_type == "application/json"
    assert "24.7" in call["contents"]
    assert "children" in call["contents"]
    assert "untrusted data" in call["config"].system_instruction


@pytest.mark.asyncio
async def test_missing_key_fails_clearly_without_constructing_sdk_client() -> None:
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY=""))
    with pytest.raises(AIConfigurationError, match="backend/.env"):
        await service.daily_routine(_report(), HouseholdProfile())


@pytest.mark.asyncio
async def test_rate_limited_sdk_response_is_translated_to_429() -> None:
    rate_limit = RuntimeError("RESOURCE_EXHAUSTED")
    rate_limit.code = 429
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=FakeClient(rate_limit))
    with pytest.raises(AIRateLimitError):
        await service.daily_routine(_report(), HouseholdProfile())


@pytest.mark.asyncio
async def test_invalid_structured_response_is_not_replaced_with_fake_advice() -> None:
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=FakeClient({"unexpected": True}))
    with pytest.raises(AirAwareError) as error:
        await service.daily_routine(_report(), HouseholdProfile())
    assert error.value.code == "ai_invalid_response"


@pytest.mark.asyncio
async def test_ungrounded_chat_measurement_is_rejected() -> None:
    service = GeminiAdvisorService(
        Settings(GEMINI_API_KEY="test-key"),
        client=FakeClient({
            "answer": "Today's AQI is 999.", "key_takeaways": [],
            "grounded_metrics_used": [], "disclaimer": "",
        }),
    )
    request = AdvisorChatRequest(latitude=22.3, longitude=70.8, question="What is the AQI?")
    with pytest.raises(AirAwareError) as error:
        await service.chat(request, _report())
    assert error.value.code == "ai_ungrounded_measurement"


@pytest.mark.asyncio
async def test_gemini_timeout_is_returned_as_gateway_timeout() -> None:
    service = GeminiAdvisorService(
        Settings(GEMINI_API_KEY="test-key"), client=FakeClient(TimeoutError("request timeout"))
    )
    with pytest.raises(AirAwareError) as error:
        await service.daily_routine(_report(), HouseholdProfile())
    assert error.value.status_code == 504
    assert error.value.code == "ai_timeout"


@pytest.mark.asyncio
async def test_pollution_explainer_normalizes_pollutant_aliases_and_uses_real_values() -> None:
    payload = {
        "overall_summary": "Outdoor modeled readings vary by pollutant.",
        "winter_smog_mechanics": "Weather can affect how pollution disperses.",
        "pollutant_breakdowns": [
            {"pollutant": label, "observed_value": "ignored", "likely_winter_sources": "Sources vary.", "family_impact_summary": "General context."}
            for label in ("PM2.5 fine particles", "PM10", "Nitrogen dioxide (NO₂)", "O₃", "Carbon monoxide (CO)", "Sulphur dioxide (SO₂)")
        ],
        "sensitive_group_guidance": [], "grounded_metrics_used": [], "disclaimer": "Educational information only.",
    }
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=FakeClient(payload))

    result = await service.explain_pollution(_report(), HouseholdProfile())

    assert {item.pollutant for item in result.pollutant_breakdowns} == {"PM2.5", "PM10", "NO2", "Ozone", "CO", "SO2"}
    assert {item.pollutant: item.observed_value for item in result.pollutant_breakdowns}["PM2.5"] == "24.7 µg/m³"
