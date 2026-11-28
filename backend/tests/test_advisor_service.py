"""Gemini adapter tests use a fake SDK transport; no live data or API key is required."""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.core.exceptions import AIConfigurationError, AIRateLimitError, AirAwareError
from app.schemas.ai import (
    AdvisorChatRequest,
    AdvisorChatResponse,
    DailyRoutineDraftResponse,
    DailyRoutineResponse,
    IndoorGuideResponse,
    PollutionExplanationResponse,
)
from app.schemas.air_quality import (
    AirQualityReport,
    AtmosphericStagnationRisk,
    HourlyForecastPoint,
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
        hourly_forecast=[
            HourlyForecastPoint(
                time=(datetime(2026, 11, 27) + timedelta(hours=hour)).isoformat(timespec="minutes"),
                us_aqi=60 + (hour % 8),
                pm2_5=18.0 + (hour % 4),
                ozone=45.0 + (hour % 5),
            )
            for hour in range(48)
        ],
        current_provenance=provenance,
        forecast_provenance=provenance.model_copy(update={"data_kind": "forecast"}),
    )


def _unavailable_report() -> AirQualityReport:
    report = _report()
    missing_current = report.current_provenance.model_copy(
        update={"fetched_at": None, "is_available": False, "is_stale": False}
    )
    missing_weather = report.current_provenance.model_copy(
        update={
            "provider": "Open-Meteo Weather",
            "fetched_at": None,
            "is_available": False,
            "is_stale": False,
        }
    )
    return report.model_copy(update={
        "current_us_aqi": None,
        "current_european_aqi": None,
        "category": "Unavailable",
        "severity": "unavailable",
        "dominant_pollutant": None,
        "pollutants": PollutantReadings(),
        "weather": WeatherSnapshot(),
        "stagnation_risk": AtmosphericStagnationRisk(
            risk_level="unavailable", summary="Weather telemetry is unavailable.", factors=[]
        ),
        "hourly_forecast": [],
        "clean_air_windows": [],
        "current_provenance": missing_current,
        "forecast_provenance": missing_current.model_copy(update={"data_kind": "forecast"}),
        "weather_provenance": missing_weather,
    })


def _stale_report() -> AirQualityReport:
    report = _report()
    current = report.current_provenance.model_copy(update={"is_cached": True, "is_stale": True})
    weather = current.model_copy(update={"provider": "Open-Meteo Weather"})
    return report.model_copy(update={
        "current_provenance": current,
        "forecast_provenance": current.model_copy(update={"data_kind": "forecast"}),
        "weather_provenance": weather,
    })


def _routine_payload() -> dict:
    return {
        "headline": "A measured pace for today",
        "schedule_date": "2026-11-27",
        "schedule_day": "today",
        "best_outdoor_window_summary": "Use the supplied forecast windows as relative comparisons.",
        "schedule": [
            {"daypart": name, "time_window": interval, "activity": f"{name} plan", "emission_saving_tip": "Choose a lower-emission route.",
             "exposure_precaution": "Adjust outdoor time to the supplied forecast.", "priority": "medium"}
            for name, interval in (("Morning", "08:00-09:00"), ("Afternoon", "13:00-14:00"), ("Evening", "18:00-19:00"))
        ],
        "commute_and_energy_tips": ["Avoid unnecessary idling."],
        "grounded_metrics_used": [],
        "disclaimer": "",
    }


def _indoor_payload(summary: str) -> dict:
    return {
        "ventilation_decision": "relative_lower_pollution_window",
        "ventilation_summary": summary,
        "actions": [],
        "avoid_indoors": ["Use the kitchen exhaust while cooking."],
        "grounded_metrics_used": [],
        "disclaimer": "Educational guidance.",
    }


class FakeAsyncModels:
    def __init__(self, content: dict | Exception | list[dict | Exception]):
        self.content = content
        self.calls: list[dict] = []

    async def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        content = self.content.pop(0) if isinstance(self.content, list) else self.content
        if isinstance(content, Exception):
            raise content
        return SimpleNamespace(text=json.dumps(content))


class FakeClient:
    def __init__(self, content: dict | Exception | list[dict | Exception]):
        self.models = FakeAsyncModels(content)
        self.aio = SimpleNamespace(models=self.models)


@pytest.mark.asyncio
async def test_configured_key_uses_async_structured_model_and_caches_result() -> None:
    client = FakeClient(_routine_payload())
    service = GeminiAdvisorService(
        Settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="gemini-test"),
        client=client,
        clock=lambda: datetime(2026, 11, 27, 8, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))),
    )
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
    assert call["config"].response_schema is DailyRoutineDraftResponse
    assert "24.7" in call["contents"]
    assert "children" in call["contents"]
    assert "ozone" in call["contents"]
    assert "nitrogen_dioxide" in call["contents"]
    assert "2026-11-27T08:00" in call["contents"]
    assert [block.daypart for block in first.schedule] == ["Morning", "Afternoon", "Evening"]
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
async def test_normal_city_question_uses_selected_location_and_exact_measurements() -> None:
    client = FakeClient({
        "answer": "Rajkot has a modeled US AQI of 83 (Moderate).",
        "key_takeaways": ["These are outdoor model estimates."],
        "grounded_metrics_used": [],
        "disclaimer": "",
    })
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=client)
    request = AdvisorChatRequest(
        latitude=22.3,
        longitude=70.8,
        location_name="Rajkot",
        timezone="Asia/Kolkata",
        question="Can you tell me the air quality of Rajkot?",
    )

    response = await service.chat(request, _report())

    assert "Rajkot" in response.answer
    assert client.models.calls[0]["config"].response_schema is AdvisorChatResponse
    context = json.loads(client.models.calls[0]["contents"])
    assert context["selected_location"]["name"] == "Rajkot"
    assert context["current_measurements"]["us_aqi"] == 83
    assert context["current_measurements"]["pollutants_ug_m3"]["PM2.5"] == 24.7
    assert context["forecast_context"]["hours"][0]["ozone_ug_m3"] is not None


@pytest.mark.asyncio
async def test_chat_grounding_allows_backend_resolved_city_telemetry() -> None:
    client = FakeClient({
        "answer": "Rajkot has a modeled US AQI of 83.",
        "key_takeaways": [], "grounded_metrics_used": [], "disclaimer": "",
    })
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=client)
    request = AdvisorChatRequest(
        latitude=22.3, longitude=70.8, location_name="Mumbai",
        question="Can you explain Rajkot's air quality?",
    )

    await service.chat(request, _report())

    context = json.loads(client.models.calls[0]["contents"])
    assert context["question"] == request.question
    assert context["selected_location"]["name"] == "Rajkot"
    assert "may resolve an explicitly requested different city" in context["task"]
    assert "If selected_location does not match" in context["task"]


@pytest.mark.asyncio
async def test_chat_with_unavailable_telemetry_returns_explicit_server_provenance() -> None:
    client = FakeClient({
        "answer": "Current city-specific readings are unavailable. I can still explain general air-quality concepts.",
        "key_takeaways": ["No live AQI or pollutant values were supplied."],
        "grounded_metrics_used": [],
        "disclaimer": "",
    })
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=client)
    request = AdvisorChatRequest(
        latitude=22.3, longitude=70.8, location_name="Rajkot",
        question="What is the current AQI?",
    )

    response = await service.chat(request, _unavailable_report())

    assert response.telemetry_provenance is not None
    assert response.telemetry_provenance.current.is_available is False
    assert response.telemetry_provenance.current.fetched_at is None
    context = json.loads(client.models.calls[0]["contents"])
    assert context["current_measurements"]["us_aqi"] is None
    assert all(value is None for value in context["current_measurements"]["pollutants_ug_m3"].values())


@pytest.mark.asyncio
async def test_indoor_and_explainer_report_unavailable_sources_without_filling_values() -> None:
    no_telemetry = _unavailable_report()
    indoor_client = FakeClient({
        **_indoor_payload("Current outdoor readings are unavailable, so ventilation timing is uncertain."),
        "ventilation_decision": "data_unavailable",
    })
    indoor = await GeminiAdvisorService(
        Settings(GEMINI_API_KEY="test-key"), client=indoor_client
    ).indoor_guide(no_telemetry, HouseholdProfile())
    assert indoor.telemetry_provenance is not None
    assert indoor.telemetry_provenance.current.is_available is False

    explanation_client = FakeClient({
        "overall_summary": "Current outdoor pollutant readings are unavailable.",
        "winter_smog_mechanics": "Weather and emissions can affect dispersion.",
        "pollutant_breakdowns": [
            {"pollutant": label, "observed_value": "ignored", "likely_winter_sources": "Sources vary.", "family_impact_summary": "General educational context."}
            for label in ("PM2.5", "PM10", "NO2", "Ozone", "CO", "SO2")
        ],
        "sensitive_group_guidance": [], "grounded_metrics_used": [], "disclaimer": "",
    })
    explanation = await GeminiAdvisorService(
        Settings(GEMINI_API_KEY="test-key"), client=explanation_client
    ).explain_pollution(no_telemetry, HouseholdProfile())
    assert explanation.telemetry_provenance is not None
    assert all(item.observed_value == "Unavailable" for item in explanation.pollutant_breakdowns)


@pytest.mark.asyncio
async def test_planner_refuses_to_invent_a_schedule_when_forecast_is_unavailable() -> None:
    client = FakeClient(_routine_payload())
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=client)

    with pytest.raises(AirAwareError) as error:
        await service.daily_routine(_unavailable_report(), HouseholdProfile())

    assert error.value.code == "planner_forecast_unavailable"
    assert not client.models.calls


@pytest.mark.asyncio
async def test_planner_refuses_to_use_stale_forecast_for_actionable_schedule() -> None:
    client = FakeClient(_routine_payload())
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=client)
    report = _stale_report()

    with pytest.raises(AirAwareError) as error:
        await service.daily_routine(report, HouseholdProfile())

    assert error.value.code == "planner_forecast_unavailable"
    assert error.value.details["stale"] is True
    assert not client.models.calls


@pytest.mark.parametrize("feature", ["indoor", "explain", "chat"])
@pytest.mark.asyncio
async def test_all_gemini_features_return_server_owned_stale_source_status(feature: str) -> None:
    if feature == "routine":
        client = FakeClient(_routine_payload())
    elif feature == "indoor":
        client = FakeClient(_indoor_payload("The supplied forecast is stale; treat it only as a relative comparison."))
    elif feature == "explain":
        client = FakeClient({
            "overall_summary": "These are stale modeled readings.",
            "winter_smog_mechanics": "Weather affects dispersion.",
            "pollutant_breakdowns": [
                {"pollutant": label, "observed_value": "ignored", "likely_winter_sources": "Sources vary.", "family_impact_summary": "General context."}
                for label in ("PM2.5", "PM10", "NO2", "Ozone", "CO", "SO2")
            ],
            "sensitive_group_guidance": [], "grounded_metrics_used": [], "disclaimer": "",
        })
    else:
        client = FakeClient({
            "answer": "The last supplied AQI was 83, but that telemetry is stale.",
            "key_takeaways": [], "grounded_metrics_used": [], "disclaimer": "",
        })
    service = GeminiAdvisorService(
        Settings(GEMINI_API_KEY="test-key"),
        client=client,
        clock=lambda: datetime(2026, 11, 27, 8, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))),
    )
    report = _stale_report()

    if feature == "routine":
        response = await service.daily_routine(report, HouseholdProfile())
    elif feature == "indoor":
        response = await service.indoor_guide(report, HouseholdProfile())
    elif feature == "explain":
        response = await service.explain_pollution(report, HouseholdProfile())
    else:
        response = await service.chat(
            AdvisorChatRequest(
                latitude=22.3, longitude=70.8, location_name="Rajkot",
                question="What is the current AQI?",
            ),
            report,
        )

    assert response.telemetry_provenance is not None
    assert response.telemetry_provenance.current.is_stale is True
    assert response.telemetry_provenance.current.fetched_at == report.current_provenance.fetched_at


def test_planner_context_keeps_only_remaining_local_dayparts_and_uses_tomorrow_late() -> None:
    local_zone = timezone(timedelta(hours=5, minutes=30))
    morning = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=FakeClient({}), clock=lambda: datetime(2026, 11, 27, 8, tzinfo=local_zone))
    afternoon = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=FakeClient({}), clock=lambda: datetime(2026, 11, 27, 14, tzinfo=local_zone))
    evening = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=FakeClient({}), clock=lambda: datetime(2026, 11, 27, 19, tzinfo=local_zone))
    late_evening = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=FakeClient({}), clock=lambda: datetime(2026, 11, 27, 21, tzinfo=local_zone))

    morning_plan = morning._planner_context(_report())
    afternoon_plan = afternoon._planner_context(_report())
    evening_plan = evening._planner_context(_report())
    tomorrow_plan = late_evening._planner_context(_report())

    assert morning_plan["remaining_dayparts"] == ["Morning", "Afternoon", "Evening"]
    assert afternoon_plan["remaining_dayparts"] == ["Afternoon", "Evening"]
    assert afternoon_plan["schedule_day"] == "today"
    assert evening_plan["remaining_dayparts"] == ["Evening"]
    assert evening_plan["schedule_day"] == "today"
    assert tomorrow_plan["schedule_day"] == "tomorrow"
    assert tomorrow_plan["schedule_date"] == "2026-11-28"
    assert all(item["time"] >= "2026-11-28T05:00" for item in tomorrow_plan["future_forecast"])


@pytest.mark.asyncio
async def test_planner_uses_server_assigned_future_forecast_times() -> None:
    payload = _routine_payload()
    payload["schedule"][0]["time_window"] = "07:00-08:00"
    service = GeminiAdvisorService(
        Settings(GEMINI_API_KEY="test-key"),
        client=FakeClient(payload),
        clock=lambda: datetime(2026, 11, 27, 8, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))),
    )

    result = await service.daily_routine(_report(), HouseholdProfile())

    plan = service._planner_context(_report())
    assert result.schedule[0].time_window == plan["schedule_windows"]["Morning"]["time_window"]
    assert result.schedule[0].time_window != "07:00-08:00"
    forecast_times = {item["time"][-5:] for item in plan["future_forecast"]}
    assert all(
        start in forecast_times and end in forecast_times
        for start, end in (block.time_window.split("-") for block in result.schedule)
    )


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
    client = FakeClient(payload)
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=client)

    result = await service.explain_pollution(_report(), HouseholdProfile())

    assert {item.pollutant for item in result.pollutant_breakdowns} == {"PM2.5", "PM10", "NO2", "Ozone", "CO", "SO2"}
    assert client.models.calls[0]["config"].response_schema is PollutionExplanationResponse
    assert {item.pollutant: item.observed_value for item in result.pollutant_breakdowns}["PM2.5"] == "24.7 µg/m³"


@pytest.mark.asyncio
async def test_indoor_advisor_uses_outdoor_context_and_never_labels_ventilation_safe() -> None:
    payload = _indoor_payload(
        "The forecast includes a relative outdoor improvement; this is not a safe-period guarantee."
    )
    client = FakeClient(payload)
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=client)

    response = await service.indoor_guide(_report(), HouseholdProfile())

    assert response.ventilation_decision == "relative_lower_pollution_window"
    assert client.models.calls[0]["config"].response_schema is IndoorGuideResponse
    context = json.loads(client.models.calls[0]["contents"])
    assert "no indoor sensors" in context["indoor_measurements"]
    assert context["telemetry"]["location"]["name"] == "Rajkot"
    assert context["telemetry"]["current_provenance"]["data_kind"] == "modeled_estimate"
    assert context["household_profile"] == HouseholdProfile().model_dump(mode="json")
    assert "outdoor data only" in context["task"]
    assert "Do not invent pollutant readings" in context["task"]
    assert "Never describe a forecast period or ventilation choice as safe" in client.models.calls[0]["config"].system_instruction


@pytest.mark.asyncio
async def test_indoor_advisor_retries_ungrounded_values_then_returns_valid_guidance() -> None:
    """A hallucinated indoor reading/time is corrected once without weakening validation."""
    invalid = _indoor_payload(
        "Indoor PM2.5 is 12 ug/m3 and humidity is forty five percent; open windows at 08:30."
    )
    valid = _indoor_payload(
        "Outdoor conditions are modeled estimates. The forecast shows a relative improvement, "
        "not a guaranteed safe period. Indoor conditions are unknown; use the kitchen exhaust "
        "and reduce dust at its source."
    )
    client = FakeClient([invalid, valid])
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=client)

    response = await service.indoor_guide(_report(), HouseholdProfile(sensitivities=["children"]))

    assert response.ventilation_summary == valid["ventilation_summary"]
    assert response.grounded_metrics_used == GeminiAdvisorService._grounded_metrics(_report())
    assert len(client.models.calls) == 2
    first_context = json.loads(client.models.calls[0]["contents"])
    assert first_context["household_profile"]["sensitivities"] == ["children"]
    assert first_context["telemetry"]["current_us_aqi"] == 83
    retry_task = json.loads(client.models.calls[1]["contents"])["task"]
    assert "previous draft contained an unsupported number or time" in retry_task
    assert "Keep indoor conditions explicitly unknown" in retry_task


def test_indoor_text_guard_rejects_number_words_as_unverified_measurements() -> None:
    response = IndoorGuideResponse(
        ventilation_decision="data_unavailable",
        ventilation_summary="Indoor humidity may be forty-five percent.",
        actions=[],
        avoid_indoors=[],
        grounded_metrics_used=[],
        disclaimer="Educational guidance.",
    )

    with pytest.raises(AirAwareError) as error:
        GeminiAdvisorService._validate_indoor_response_text(response)

    assert error.value.code == "ai_ungrounded_measurement"


@pytest.mark.asyncio
async def test_indoor_advisor_still_rejects_invalid_response_after_single_retry() -> None:
    """Persistent unsupported indoor readings remain blocked by grounding validation."""
    invalid = _indoor_payload("Indoor PM2.5 is 12 ug/m3 and humidity is 45%.")
    client = FakeClient([invalid, invalid])
    service = GeminiAdvisorService(Settings(GEMINI_API_KEY="test-key"), client=client)

    with pytest.raises(AirAwareError) as error:
        await service.indoor_guide(_report(), HouseholdProfile())

    assert error.value.code == "ai_ungrounded_measurement"
    assert len(client.models.calls) == 2
