"""Schemas for locations, air quality telemetry, weather, and smog windows."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import DataProvenance

AQICategory = Literal[
    "Good",
    "Moderate",
    "Unhealthy for Sensitive Groups",
    "Unhealthy",
    "Very Unhealthy",
    "Hazardous",
    "Unavailable",
]

PollutionSeverity = Literal[
    "minimal",
    "moderate",
    "elevated",
    "high",
    "very_high",
    "severe",
    "unavailable",
]

StagnationRiskLevel = Literal["low", "moderate", "high", "unavailable"]


class LocationResult(BaseModel):
    """Geocoded city or neighborhood entry."""

    name: str
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    country: str | None = None
    admin1: str | None = None
    timezone: str = "auto"


class LocationSearchResponse(BaseModel):
    """Response for GET /api/locations/search."""

    query: str
    results: list[LocationResult]
    provider: str = "Open-Meteo Geocoding"


class PollutantReadings(BaseModel):
    """Atmospheric concentrations in micrograms/m3 (nullable when upstream omits a sensor/model field)."""

    pm2_5: float | None = Field(default=None, description="Fine particulate matter (ug/m3)")
    pm10: float | None = Field(default=None, description="Coarse particulate matter (ug/m3)")
    nitrogen_dioxide: float | None = Field(default=None, description="NO2 (ug/m3)")
    sulphur_dioxide: float | None = Field(default=None, description="SO2 (ug/m3)")
    ozone: float | None = Field(default=None, description="O3 (ug/m3)")
    carbon_monoxide: float | None = Field(default=None, description="CO (ug/m3)")


class WeatherSnapshot(BaseModel):
    """Meteorological context relevant to winter smog trapping and dispersion."""

    temperature_c: float | None = None
    relative_humidity_pct: float | None = None
    wind_speed_kmh: float | None = None
    wind_direction_deg: float | None = None
    surface_pressure_hpa: float | None = None
    boundary_layer_height_m: float | None = None
    precipitation_mm: float | None = None


class AtmosphericStagnationRisk(BaseModel):
    """Deterministic atmospheric stagnation risk based on meteorological indicators."""

    risk_level: StagnationRiskLevel
    summary: str
    factors: list[str] = Field(default_factory=list)


class CleanAirWindow(BaseModel):
    """Contiguous forecast time window with comparatively lower AQI."""

    start_time: str
    end_time: str
    average_us_aqi: int | None = None
    max_us_aqi: int | None = None
    category: AQICategory
    note: str


class HourlyForecastPoint(BaseModel):
    """Single hourly forecast entry combining AQ and weather dispersion metrics."""

    time: str
    us_aqi: int | None = None
    european_aqi: int | None = None
    category: AQICategory = "Unavailable"
    pm2_5: float | None = None
    pm10: float | None = None
    nitrogen_dioxide: float | None = None
    ozone: float | None = None
    temperature_c: float | None = None
    wind_speed_kmh: float | None = None
    boundary_layer_height_m: float | None = None


class AirQualityReport(BaseModel):
    """Complete live telemetry, deterministic smog diagnostics, and 48h forecast."""

    location: LocationResult
    current_us_aqi: int | None = None
    current_european_aqi: int | None = None
    category: AQICategory = "Unavailable"
    severity: PollutionSeverity = "unavailable"
    dominant_pollutant: str | None = None
    pollutants: PollutantReadings
    weather: WeatherSnapshot
    stagnation_risk: AtmosphericStagnationRisk
    clean_air_windows: list[CleanAirWindow] = Field(default_factory=list)
    hourly_forecast: list[HourlyForecastPoint] = Field(default_factory=list)
    current_provenance: DataProvenance
    forecast_provenance: DataProvenance
    weather_provenance: DataProvenance | None = None
    health_disclaimer: str = (
        "Informational environmental guidance only — not medical advice or a clinical diagnosis. "
        "Consult a qualified healthcare professional for acute respiratory symptoms."
    )
