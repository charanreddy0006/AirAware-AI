"""Regression tests for Phase 3.6 Quality Audit fixes."""

from app.schemas.air_quality import (
    AtmosphericStagnationRisk,
    HourlyForecastPoint,
    PollutantReadings,
    WeatherSnapshot,
)
from app.services.smog_analytics import (
    assess_stagnation_risk,
    classify_us_aqi,
    find_clean_air_windows,
    identify_dominant_pollutant,
)


class TestStagnationTerminology:
    """Verify stagnation risk output never claims confirmed temperature inversion."""

    def test_high_risk_summary_uses_stagnation_term(self) -> None:
        result = assess_stagnation_risk(
            WeatherSnapshot(
                boundary_layer_height_m=95.0,
                wind_speed_kmh=3.2,
                relative_humidity_pct=82.0,
                precipitation_mm=0.0,
            ),
            PollutantReadings(pm2_5=72.0),
        )
        assert result.risk_level == "high"
        assert "stagnation" in result.summary.lower()
        # Must NOT claim a confirmed temperature inversion
        assert "temperature inversion" not in result.summary.lower()
        assert "inversion detected" not in result.summary.lower()

    def test_moderate_risk_no_inversion_claim(self) -> None:
        result = assess_stagnation_risk(
            WeatherSnapshot(
                boundary_layer_height_m=400.0,
                wind_speed_kmh=9.0,
                relative_humidity_pct=60.0,
            ),
            PollutantReadings(pm2_5=22.0),
        )
        assert result.risk_level == "moderate"
        assert "temperature inversion" not in result.summary.lower()

    def test_low_risk_no_inversion_claim(self) -> None:
        result = assess_stagnation_risk(
            WeatherSnapshot(
                boundary_layer_height_m=1200.0,
                wind_speed_kmh=20.0,
                relative_humidity_pct=40.0,
                precipitation_mm=2.0,
            ),
            PollutantReadings(pm2_5=8.0),
        )
        assert result.risk_level == "low"
        assert "temperature inversion" not in result.summary.lower()

    def test_unavailable_no_inversion_claim(self) -> None:
        result = assess_stagnation_risk(
            WeatherSnapshot(),
            PollutantReadings(),
        )
        assert result.risk_level == "unavailable"
        assert "temperature inversion" not in result.summary.lower()

    def test_factors_do_not_contain_inversion_claim(self) -> None:
        """Every factor string should describe meteorological indicators, not claim inversion."""
        result = assess_stagnation_risk(
            WeatherSnapshot(
                boundary_layer_height_m=120.0,
                wind_speed_kmh=2.0,
                relative_humidity_pct=90.0,
                precipitation_mm=0.0,
            ),
            PollutantReadings(pm2_5=95.0),
        )
        for factor in result.factors:
            assert "confirmed inversion" not in factor.lower()
            assert "temperature inversion detected" not in factor.lower()


class TestCleanAirWindowDisclaimers:
    """Verify clean-air window notes explicitly state relative improvement disclaimers."""

    def test_good_range_note_mentions_relative(self) -> None:
        forecast = [
            HourlyForecastPoint(time="2026-11-27T13:00", us_aqi=42),
            HourlyForecastPoint(time="2026-11-27T14:00", us_aqi=38),
            HourlyForecastPoint(time="2026-11-27T15:00", us_aqi=45),
            HourlyForecastPoint(time="2026-11-27T16:00", us_aqi=120),
        ]
        windows = find_clean_air_windows(forecast)
        assert len(windows) >= 1
        # Note must clarify this is a relative improvement, not guaranteed safe
        note_lower = windows[0].note.lower()
        assert "relative" in note_lower or "not a guarantee" in note_lower

    def test_elevated_range_note_mentions_relative(self) -> None:
        forecast = [
            HourlyForecastPoint(time="2026-11-27T08:00", us_aqi=240),
            HourlyForecastPoint(time="2026-11-27T13:00", us_aqi=160),
            HourlyForecastPoint(time="2026-11-27T14:00", us_aqi=155),
            HourlyForecastPoint(time="2026-11-27T20:00", us_aqi=270),
        ]
        windows = find_clean_air_windows(forecast)
        assert len(windows) >= 1
        note_lower = windows[0].note.lower()
        assert "relative" in note_lower
        assert "elevated" in note_lower


class TestStagnationAssessmentSchema:
    """Verify schema names the meteorological indicator accurately."""

    def test_schema_docstring(self) -> None:
        docstring = AtmosphericStagnationRisk.__doc__ or ""
        assert "temperature-inversion" not in docstring.lower()
        assert "temperature inversion" not in docstring.lower()


class TestHemisphereCoordinates:
    """Verify backend schema supports negative lat/lon correctly."""

    def test_southern_hemisphere(self) -> None:
        from app.schemas.air_quality import LocationResult

        loc = LocationResult(name="Sydney", latitude=-33.86, longitude=151.21)
        assert loc.latitude < 0
        assert loc.longitude > 0

    def test_western_hemisphere(self) -> None:
        from app.schemas.air_quality import LocationResult

        loc = LocationResult(name="New York", latitude=40.71, longitude=-74.01)
        assert loc.latitude > 0
        assert loc.longitude < 0


def test_us_aqi_category_boundaries() -> None:
    assert [classify_us_aqi(value)[0] for value in (0, 50, 51, 100, 101, 150, 151, 200, 201, 300, 301, 500, 501)] == [
        "Good", "Good", "Moderate", "Moderate", "Unhealthy for Sensitive Groups",
        "Unhealthy for Sensitive Groups", "Unhealthy", "Unhealthy", "Very Unhealthy",
        "Very Unhealthy", "Hazardous", "Hazardous", "Hazardous",
    ]


def test_dominant_pollutant_uses_highest_normalized_subindex() -> None:
    readings = PollutantReadings(pm2_5=12.0, pm10=110.0, nitrogen_dioxide=20.0)
    assert identify_dominant_pollutant(readings) == "PM10"


def test_debug_configuration_accepts_deployment_labels(monkeypatch) -> None:
    from app.core.config import Settings

    for value, expected in (("release", False), ("production", False), ("true", True), ("0", False)):
        monkeypatch.setenv("DEBUG", value)
        assert Settings().DEBUG is expected
