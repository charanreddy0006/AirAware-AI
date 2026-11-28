"""Structured AI request and response schemas for Gemini advisor endpoints."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import DataProvenance
from app.schemas.profile import HouseholdProfile


class AdvisorTelemetryProvenance(BaseModel):
    """Server-owned source freshness supplied alongside generated guidance."""

    current: DataProvenance
    forecast: DataProvenance
    weather: DataProvenance | None = None


class AdvisorLocationRequest(BaseModel):
    """Base request identifying coordinates and household context."""

    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    location_name: str = Field(default="Selected Location", max_length=120)
    timezone: str = Field(default="auto", max_length=64)
    profile: HouseholdProfile = Field(default_factory=HouseholdProfile)


class RoutineTimeBlock(BaseModel):
    """Actionable low-emission daily routine block."""

    daypart: Literal["Morning", "Afternoon", "Evening"]
    time_window: str
    activity: str
    emission_saving_tip: str
    exposure_precaution: str
    priority: Literal["high", "medium", "low"]


class DailyRoutineResponse(BaseModel):
    """Structured low-emission daily routine generated from live smog data."""

    headline: str
    schedule_date: str
    schedule_day: Literal["today", "tomorrow"]
    best_outdoor_window_summary: str
    schedule: list[RoutineTimeBlock]
    commute_and_energy_tips: list[str]
    grounded_metrics_used: list[str]
    disclaimer: str
    model_used: str = "gemini"
    is_cached: bool = False
    telemetry_provenance: AdvisorTelemetryProvenance | None = None


class DailyRoutineDraftBlock(BaseModel):
    """Gemini-authored routine content; server assigns validated forecast times."""

    daypart: Literal["Morning", "Afternoon", "Evening"]
    activity: str
    emission_saving_tip: str
    exposure_precaution: str
    priority: Literal["high", "medium", "low"]


class DailyRoutineDraftResponse(BaseModel):
    """Structured family routine content without model-generated clock ranges."""

    headline: str
    schedule_date: str
    schedule_day: Literal["today", "tomorrow"]
    best_outdoor_window_summary: str
    schedule: list[DailyRoutineDraftBlock]
    commute_and_energy_tips: list[str]
    grounded_metrics_used: list[str]
    disclaimer: str


class IndoorActionItem(BaseModel):
    """Prioritized indoor air-quality improvement action."""

    title: str
    rationale: str
    cost_tier: Literal["zero_cost", "low_cost", "equipment"]
    priority: Literal["immediate", "today", "ongoing"]


class IndoorGuideResponse(BaseModel):
    """Structured indoor air-quality improvement plan."""

    ventilation_decision: Literal[
        "seal_and_filter",
        "brief_cross_ventilation",
        "relative_lower_pollution_window",
        "data_unavailable",
    ]
    ventilation_summary: str
    actions: list[IndoorActionItem]
    avoid_indoors: list[str]
    grounded_metrics_used: list[str]
    disclaimer: str
    model_used: str = "gemini"
    is_cached: bool = False
    telemetry_provenance: AdvisorTelemetryProvenance | None = None


class PollutantExplanationItem(BaseModel):
    """Plain-language explanation of an active pollutant."""

    pollutant: str
    observed_value: str
    likely_winter_sources: str
    family_impact_summary: str


class PollutionExplanationResponse(BaseModel):
    """Structured explanation of current pollution impact."""

    overall_summary: str
    winter_smog_mechanics: str
    pollutant_breakdowns: list[PollutantExplanationItem]
    sensitive_group_guidance: list[str]
    grounded_metrics_used: list[str]
    disclaimer: str
    model_used: str = "gemini"
    is_cached: bool = False
    telemetry_provenance: AdvisorTelemetryProvenance | None = None


class ChatMessage(BaseModel):
    """Single message in the grounded Q&A conversation."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=1500)


class AdvisorChatRequest(AdvisorLocationRequest):
    """Request for grounded conversational smog Q&A."""

    question: str = Field(..., min_length=2, max_length=600)
    history: list[ChatMessage] = Field(default_factory=list, max_length=8)


class AdvisorChatResponse(BaseModel):
    """Grounded assistant answer citing live telemetry."""

    answer: str
    key_takeaways: list[str]
    grounded_metrics_used: list[str]
    disclaimer: str
    model_used: str = "gemini"
    is_cached: bool = False
    telemetry_provenance: AdvisorTelemetryProvenance | None = None
