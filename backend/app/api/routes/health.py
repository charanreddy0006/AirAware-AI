"""Application liveness endpoint; it does not probe external telemetry providers."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Application liveness (external providers are not probed)",
)
async def health_check(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Return process status and safe configuration metadata without upstream calls."""
    return HealthResponse(
        status="ok",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        gemini_configured=settings.gemini_configured,
        station_observations_enabled=False,
        timestamp_utc=datetime.now(UTC),
    )
