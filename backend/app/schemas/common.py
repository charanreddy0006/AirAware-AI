"""Shared schema primitives and data provenance models."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DataKind = Literal["modeled_estimate", "forecast", "station_observation"]


class DataProvenance(BaseModel):
    """Explicit attribution distinguishing modeled estimates, forecasts, and station observations."""

    provider: str = Field(..., description="Upstream data provider name, e.g., Open-Meteo")
    data_kind: DataKind = Field(
        ...,
        description="Whether values are modeled estimates, forecasts, or physical station readings.",
    )
    observed_at: str | None = Field(
        default=None,
        description="ISO timestamp of the observation or valid forecast hour in local/UTC time.",
    )
    fetched_at: datetime | None = Field(
        default=None,
        description="UTC timestamp of the last successful retrieval, if available.",
    )
    is_available: bool = Field(default=True, description="Whether provider telemetry is available.")
    is_cached: bool = Field(default=False, description="Whether served from backend TTL cache.")
    is_stale: bool = Field(default=False, description="Whether the cache TTL expired before this response was served.")
    rate_limited: bool = Field(default=False, description="Whether this provider blocked refresh due to its rate limit.")
    station_note: str = Field(
        default=(
            "Values are gridded atmospheric model estimates/forecasts from Open-Meteo; "
            "physical ground-station feeds (e.g., OpenAQ) are not connected in this release."
        ),
        description="Human-readable disclosure of measurement methodology.",
    )


class HealthResponse(BaseModel):
    """Health check response returned by GET /api/health."""

    status: Literal["ok"] = "ok"
    app_name: str
    version: str
    environment: str
    gemini_configured: bool
    station_observations_enabled: bool = False
    timestamp_utc: datetime
