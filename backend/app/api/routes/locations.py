"""Location search endpoints backed by Open-Meteo Geocoding."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.schemas.air_quality import LocationSearchResponse
from app.services.air_quality_service import AirQualityService

router = APIRouter(prefix="/locations", tags=["locations"])


def get_air_quality_service(request: Request) -> AirQualityService:
    """Retrieve the shared AirQualityService instance from app state."""
    return request.app.state.air_quality_service


@router.get(
    "/search",
    response_model=LocationSearchResponse,
    summary="Search cities and districts by name",
)
async def search_locations(
    service: Annotated[AirQualityService, Depends(get_air_quality_service)],
    q: Annotated[str, Query(min_length=1, max_length=100, description="City or district name")],
    count: Annotated[int, Query(ge=1, le=10)] = 6,
) -> LocationSearchResponse:
    """Search matching cities via Open-Meteo Geocoding."""
    cleaned = q.strip()
    if len(cleaned) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Search query must contain at least 2 non-whitespace characters.",
        )
    return await service.search_locations(cleaned, count=count)
