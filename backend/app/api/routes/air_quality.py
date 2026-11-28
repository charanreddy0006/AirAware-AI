"""Air quality telemetry and forecast endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.schemas.air_quality import AirQualityReport
from app.services.air_quality_service import AirQualityService

router = APIRouter(tags=["air-quality"])


def get_air_quality_service(request: Request) -> AirQualityService:
    """Retrieve the shared AirQualityService instance from app state."""
    return request.app.state.air_quality_service


@router.get(
    "/air-quality",
    response_model=AirQualityReport,
    summary="Get live modeled air quality, weather dispersion, and 48h forecast",
)
async def get_air_quality(
    request: Request,
    response: Response,
    service: Annotated[AirQualityService, Depends(get_air_quality_service)],
    lat: Annotated[float, Query(ge=-90.0, le=90.0, description="Latitude (-90 to 90)")],
    lon: Annotated[float, Query(ge=-180.0, le=180.0, description="Longitude (-180 to 180)")],
    timezone: Annotated[str, Query(min_length=1, max_length=64)] = "auto",
    name: Annotated[str, Query(min_length=1, max_length=120)] = "Selected Coordinates",
) -> AirQualityReport:
    """Fetch live Open-Meteo AQ + weather telemetry and deterministic smog analytics."""
    report = await service.get_air_quality_report(
        latitude=lat,
        longitude=lon,
        timezone=timezone.strip(),
        location_name=name.strip(),
    )
    weather_rate_limited = bool(
        report.weather_provenance and report.weather_provenance.rate_limited
    )
    if report.current_provenance.rate_limited or weather_rate_limited:
        retry_after = await request.app.state.open_meteo_client.cooldown_remaining_seconds()
        if retry_after is not None:
            response.headers["Retry-After"] = str(retry_after)
            response.headers["X-Provider-Rate-Limited"] = "true"
    return report
