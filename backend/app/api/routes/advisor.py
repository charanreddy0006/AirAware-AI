"""Rate-limited, telemetry-grounded Gemini advisor routes."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.config import get_settings
from app.core.exceptions import AirAwareError, UpstreamUnavailableError
from app.core.rate_limit import limiter
from app.schemas.ai import (
    AdvisorChatRequest,
    AdvisorChatResponse,
    AdvisorLocationRequest,
    DailyRoutineResponse,
    IndoorGuideResponse,
    PollutionExplanationResponse,
)
from app.schemas.air_quality import (
    AirQualityReport,
    AtmosphericStagnationRisk,
    LocationResult,
    PollutantReadings,
    WeatherSnapshot,
)
from app.schemas.common import DataProvenance
from app.services.advisor_service import GeminiAdvisorService
from app.services.air_quality_service import AirQualityService

router = APIRouter(prefix="/advisor", tags=["advisor"])
_LOCATION_INTENT = re.compile(
    r"\b(?:in|of|for|near|around)\s+(?P<place>[\w][\w.' -]{0,55}?)(?=\s+(?:today|now|currently|please|right now|this morning|this afternoon|this evening|in|of|for|near|around)\b|[?.,!;:]|$)",
    re.IGNORECASE,
)
_NON_PLACE_PHRASES = {
    "my family", "our family", "my home", "our home", "the family",
    "sensitive groups", "children", "my children", "our children", "the city",
}
_GENERIC_PLACE_LEADS = {
    "a", "an", "the", "my", "our", "their", "people", "children", "family",
    "families", "outdoor", "indoor", "exercise", "activity", "activities", "me", "us",
}


def _requested_city(question: str) -> str | None:
    """Extract an explicitly named place after common location prepositions."""
    for match in _LOCATION_INTENT.finditer(question):
        candidate = " ".join(match.group("place").split()).strip(" .'")
        first_word = candidate.casefold().split(" ", 1)[0] if candidate else ""
        if candidate and candidate.casefold() not in _NON_PLACE_PHRASES and first_word not in _GENERIC_PLACE_LEADS:
            return candidate
    return None


def _configured_ai_limit() -> str:
    return get_settings().AI_RATE_LIMIT


def get_advisor_service(request: Request) -> GeminiAdvisorService:
    return request.app.state.advisor_service


def get_air_quality_service(request: Request) -> AirQualityService:
    return request.app.state.air_quality_service


async def _telemetry(body: AdvisorLocationRequest, service: AirQualityService):
    return await service.get_air_quality_report(
        latitude=body.latitude,
        longitude=body.longitude,
        timezone=body.timezone,
        location_name=body.location_name,
    )


def _unavailable_report(
    *, latitude: float, longitude: float, timezone: str, location_name: str,
    error: UpstreamUnavailableError,
) -> AirQualityReport:
    """Represent missing provider data explicitly so limited AI guidance can still work."""
    rate_limited = error.details.get("rate_limited") is True
    return AirQualityReport(
        location=LocationResult(
            name=location_name,
            latitude=latitude,
            longitude=longitude,
            timezone=timezone,
        ),
        current_us_aqi=None,
        current_european_aqi=None,
        category="Unavailable",
        severity="unavailable",
        dominant_pollutant=None,
        pollutants=PollutantReadings(),
        weather=WeatherSnapshot(),
        stagnation_risk=AtmosphericStagnationRisk(
            risk_level="unavailable",
            summary="Weather telemetry is unavailable.",
            factors=[],
        ),
        hourly_forecast=[],
        clean_air_windows=[],
        current_provenance=DataProvenance(
            provider="Open-Meteo Air Quality",
            data_kind="modeled_estimate",
            fetched_at=None,
            is_available=False,
            rate_limited=rate_limited,
            station_note="No successful air-quality retrieval is available for this request.",
        ),
        forecast_provenance=DataProvenance(
            provider="Open-Meteo Air Quality",
            data_kind="forecast",
            fetched_at=None,
            is_available=False,
            rate_limited=rate_limited,
            station_note="No successful air-quality forecast retrieval is available for this request.",
        ),
        weather_provenance=DataProvenance(
            provider="Open-Meteo Weather",
            data_kind="modeled_estimate",
            fetched_at=None,
            is_available=False,
            rate_limited=rate_limited,
            station_note="No successful weather retrieval is available for this request.",
        ),
    )


async def _advisor_telemetry(body: AdvisorLocationRequest, service: AirQualityService) -> AirQualityReport:
    try:
        return await _telemetry(body, service)
    except UpstreamUnavailableError as error:
        return _unavailable_report(
            latitude=body.latitude,
            longitude=body.longitude,
            timezone=body.timezone,
            location_name=body.location_name,
            error=error,
        )


@router.post("/routine", response_model=DailyRoutineResponse)
@limiter.limit(_configured_ai_limit)
async def daily_routine(
    request: Request,
    body: AdvisorLocationRequest,
    advisor: Annotated[GeminiAdvisorService, Depends(get_advisor_service)],
    telemetry: Annotated[AirQualityService, Depends(get_air_quality_service)],
) -> DailyRoutineResponse:
    advisor.ensure_configured()
    return await advisor.daily_routine(await _advisor_telemetry(body, telemetry), body.profile)


@router.post("/indoor", response_model=IndoorGuideResponse)
@limiter.limit(_configured_ai_limit)
async def indoor_guide(
    request: Request,
    body: AdvisorLocationRequest,
    advisor: Annotated[GeminiAdvisorService, Depends(get_advisor_service)],
    telemetry: Annotated[AirQualityService, Depends(get_air_quality_service)],
) -> IndoorGuideResponse:
    advisor.ensure_configured()
    return await advisor.indoor_guide(await _advisor_telemetry(body, telemetry), body.profile)


@router.post("/explain", response_model=PollutionExplanationResponse)
@limiter.limit(_configured_ai_limit)
async def explain_pollution(
    request: Request,
    body: AdvisorLocationRequest,
    advisor: Annotated[GeminiAdvisorService, Depends(get_advisor_service)],
    telemetry: Annotated[AirQualityService, Depends(get_air_quality_service)],
) -> PollutionExplanationResponse:
    advisor.ensure_configured()
    return await advisor.explain_pollution(await _advisor_telemetry(body, telemetry), body.profile)


async def _resolve_chat_report(
    question: str, report: AirQualityReport, telemetry: AirQualityService
) -> AirQualityReport:
    requested_city = _requested_city(question)
    if not requested_city or requested_city.casefold() == report.location.name.casefold():
        return report
    results = await telemetry.search_locations(requested_city, count=6)
    exact_matches = [item for item in results.results if item.name.casefold() == requested_city.casefold()]
    if not exact_matches:
        raise AirAwareError(
            f"I couldn't match '{requested_city}' to a city. Select the city in search before asking about its air quality.",
            code="chat_location_unresolved",
            status_code=422,
            details={"provider": "open_meteo_geocoding"},
        )
    match = exact_matches[0]
    try:
        return await telemetry.get_air_quality_report(
            latitude=match.latitude,
            longitude=match.longitude,
            timezone=match.timezone,
            location_name=match.name,
        )
    except UpstreamUnavailableError as error:
        return _unavailable_report(
            latitude=match.latitude,
            longitude=match.longitude,
            timezone=match.timezone,
            location_name=match.name,
            error=error,
        )


@router.post("/chat", response_model=AdvisorChatResponse)
@limiter.limit(_configured_ai_limit)
async def chat(
    request: Request,
    body: AdvisorChatRequest,
    advisor: Annotated[GeminiAdvisorService, Depends(get_advisor_service)],
    telemetry: Annotated[AirQualityService, Depends(get_air_quality_service)],
) -> AdvisorChatResponse:
    advisor.ensure_configured()
    selected_report = await _advisor_telemetry(body, telemetry)
    report = await _resolve_chat_report(body.question, selected_report, telemetry)
    response = await advisor.chat(body, report)
    if report.location.name.casefold() != selected_report.location.name.casefold():
        response = response.model_copy(update={"answer": f"For {report.location.name}: {response.answer}"})
    return response
