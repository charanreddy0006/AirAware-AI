"""Rate-limited, telemetry-grounded Gemini advisor routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.schemas.ai import (
    AdvisorChatRequest,
    AdvisorChatResponse,
    AdvisorLocationRequest,
    DailyRoutineResponse,
    IndoorGuideResponse,
    PollutionExplanationResponse,
)
from app.services.advisor_service import GeminiAdvisorService
from app.services.air_quality_service import AirQualityService

router = APIRouter(prefix="/advisor", tags=["advisor"])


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


@router.post("/routine", response_model=DailyRoutineResponse)
@limiter.limit(_configured_ai_limit)
async def daily_routine(
    request: Request,
    body: AdvisorLocationRequest,
    advisor: Annotated[GeminiAdvisorService, Depends(get_advisor_service)],
    telemetry: Annotated[AirQualityService, Depends(get_air_quality_service)],
) -> DailyRoutineResponse:
    advisor.ensure_configured()
    return await advisor.daily_routine(await _telemetry(body, telemetry), body.profile)


@router.post("/indoor", response_model=IndoorGuideResponse)
@limiter.limit(_configured_ai_limit)
async def indoor_guide(
    request: Request,
    body: AdvisorLocationRequest,
    advisor: Annotated[GeminiAdvisorService, Depends(get_advisor_service)],
    telemetry: Annotated[AirQualityService, Depends(get_air_quality_service)],
) -> IndoorGuideResponse:
    advisor.ensure_configured()
    return await advisor.indoor_guide(await _telemetry(body, telemetry), body.profile)


@router.post("/explain", response_model=PollutionExplanationResponse)
@limiter.limit(_configured_ai_limit)
async def explain_pollution(
    request: Request,
    body: AdvisorLocationRequest,
    advisor: Annotated[GeminiAdvisorService, Depends(get_advisor_service)],
    telemetry: Annotated[AirQualityService, Depends(get_air_quality_service)],
) -> PollutionExplanationResponse:
    advisor.ensure_configured()
    return await advisor.explain_pollution(await _telemetry(body, telemetry), body.profile)


@router.post("/chat", response_model=AdvisorChatResponse)
@limiter.limit(_configured_ai_limit)
async def chat(
    request: Request,
    body: AdvisorChatRequest,
    advisor: Annotated[GeminiAdvisorService, Depends(get_advisor_service)],
    telemetry: Annotated[AirQualityService, Depends(get_air_quality_service)],
) -> AdvisorChatResponse:
    advisor.ensure_configured()
    report = await _telemetry(body, telemetry)
    return await advisor.chat(body, report)
