"""Pydantic schema exports."""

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
    CleanAirWindow,
    HourlyForecastPoint,
    LocationResult,
    LocationSearchResponse,
    PollutantReadings,
    WeatherSnapshot,
)
from app.schemas.common import DataKind, DataProvenance, HealthResponse
from app.schemas.profile import HouseholdProfile

__all__ = [
    "AdvisorChatRequest",
    "AdvisorChatResponse",
    "AdvisorLocationRequest",
    "AirQualityReport",
    "AtmosphericStagnationRisk",
    "CleanAirWindow",
    "DailyRoutineResponse",
    "DataKind",
    "DataProvenance",
    "HealthResponse",
    "HourlyForecastPoint",
    "HouseholdProfile",
    "IndoorGuideResponse",
    "LocationResult",
    "LocationSearchResponse",
    "PollutantReadings",
    "PollutionExplanationResponse",
    "WeatherSnapshot",
]
