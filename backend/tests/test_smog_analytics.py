"""Unit tests for deterministic smog analytics, AQI categories, and clean-air windows."""

from app.schemas.air_quality import HourlyForecastPoint, PollutantReadings, WeatherSnapshot
from app.services.smog_analytics import (
    assess_stagnation_risk,
    classify_us_aqi,
    find_clean_air_windows,
    identify_dominant_pollutant,
)


def test_classify_us_aqi_all_thresholds() -> None:
    """Verify US EPA AQI breakpoints and unavailable handling."""
    assert classify_us_aqi(None) == ("Unavailable", "unavailable")
    assert classify_us_aqi(-5) == ("Unavailable", "unavailable")
    assert classify_us_aqi(35) == ("Good", "minimal")
    assert classify_us_aqi(83) == ("Moderate", "moderate")
    assert classify_us_aqi(135) == ("Unhealthy for Sensitive Groups", "elevated")
    assert classify_us_aqi(180) == ("Unhealthy", "high")
    assert classify_us_aqi(240) == ("Very Unhealthy", "very_high")
    assert classify_us_aqi(350) == ("Hazardous", "severe")


def test_identify_dominant_pollutant_and_missing_values() -> None:
    """Verify deterministic dominant pollutant ranking and None when all absent."""
    assert identify_dominant_pollutant(PollutantReadings()) is None

    pm25_heavy = PollutantReadings(pm2_5=68.0, pm10=90.0, nitrogen_dioxide=40.0, ozone=60.0)
    assert identify_dominant_pollutant(pm25_heavy) == "PM2.5"

    no2_heavy = PollutantReadings(pm2_5=8.0, nitrogen_dioxide=220.0, ozone=50.0)
    assert identify_dominant_pollutant(no2_heavy) == "NO2"


def test_assess_stagnation_risk_levels() -> None:
    """Verify winter atmospheric stagnation risk across high, moderate, low, and unavailable."""
    unavailable = assess_stagnation_risk(WeatherSnapshot(), PollutantReadings())
    assert unavailable.risk_level == "unavailable"

    high_risk = assess_stagnation_risk(
        WeatherSnapshot(
            boundary_layer_height_m=95.0,
            wind_speed_kmh=3.2,
            relative_humidity_pct=82.0,
            precipitation_mm=0.0,
        ),
        PollutantReadings(pm2_5=72.0),
    )
    assert high_risk.risk_level == "high"
    assert len(high_risk.factors) >= 3

    low_risk = assess_stagnation_risk(
        WeatherSnapshot(
            boundary_layer_height_m=1100.0,
            wind_speed_kmh=18.5,
            relative_humidity_pct=45.0,
            precipitation_mm=1.2,
        ),
        PollutantReadings(pm2_5=12.0),
    )
    assert low_risk.risk_level == "low"


def test_find_clean_air_windows_clean_and_elevated_and_empty() -> None:
    """Verify clean-air window detection handles clean dips, elevated days, and missing forecasts."""
    assert find_clean_air_windows([]) == []
    assert (
        find_clean_air_windows([HourlyForecastPoint(time="2026-11-27T08:00", us_aqi=None)]) == []
    )

    forecast = [
        HourlyForecastPoint(time="2026-11-27T08:00", us_aqi=155),
        HourlyForecastPoint(time="2026-11-27T09:00", us_aqi=130),
        HourlyForecastPoint(time="2026-11-27T13:00", us_aqi=62),
        HourlyForecastPoint(time="2026-11-27T14:00", us_aqi=58),
        HourlyForecastPoint(time="2026-11-27T15:00", us_aqi=64),
        HourlyForecastPoint(time="2026-11-27T20:00", us_aqi=170),
    ]
    windows = find_clean_air_windows(forecast)
    assert len(windows) == 1
    assert windows[0].start_time == "2026-11-27T13:00"
    assert windows[0].end_time == "2026-11-27T15:00"
    assert windows[0].average_us_aqi == 61
    assert windows[0].category == "Moderate"

    elevated_forecast = [
        HourlyForecastPoint(time="2026-11-27T08:00", us_aqi=240),
        HourlyForecastPoint(time="2026-11-27T13:00", us_aqi=155),
        HourlyForecastPoint(time="2026-11-27T14:00", us_aqi=160),
        HourlyForecastPoint(time="2026-11-27T20:00", us_aqi=260),
    ]
    elevated_windows = find_clean_air_windows(elevated_forecast)
    assert len(elevated_windows) == 1
    assert "remains elevated" in elevated_windows[0].note.lower()


def test_lower_pollution_window_ranking_uses_pollutants_and_explains_comparison() -> None:
    forecast = [
        HourlyForecastPoint(time="2026-11-27T08:00", us_aqi=40, pm2_5=10, ozone=100),
        HourlyForecastPoint(time="2026-11-27T09:00", us_aqi=40, pm2_5=10, ozone=100),
        HourlyForecastPoint(time="2026-11-27T10:00", us_aqi=130, pm2_5=25, ozone=130),
        HourlyForecastPoint(time="2026-11-27T13:00", us_aqi=45, pm2_5=20, ozone=30),
        HourlyForecastPoint(time="2026-11-27T14:00", us_aqi=45, pm2_5=20, ozone=30),
    ]

    windows = find_clean_air_windows(forecast, max_windows=1)

    assert windows[0].start_time == "2026-11-27T13:00"
    assert "Ozone" in windows[0].note
    assert "Relative comparison" in windows[0].note
    assert "not guaranteed safe" in windows[0].note
