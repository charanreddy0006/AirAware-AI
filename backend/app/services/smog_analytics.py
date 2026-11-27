"""Deterministic AQI categorization, stagnation risk, and lower-pollution window calculations."""

from app.schemas.air_quality import (
    AQICategory,
    AtmosphericStagnationRisk,
    CleanAirWindow,
    HourlyForecastPoint,
    PollutantReadings,
    PollutionSeverity,
    WeatherSnapshot,
)

# Documented US EPA AQI breakpoints: (upper_bound, category, severity)
_US_AQI_THRESHOLDS: list[tuple[int, AQICategory, PollutionSeverity]] = [
    (50, "Good", "minimal"),
    (100, "Moderate", "moderate"),
    (150, "Unhealthy for Sensitive Groups", "elevated"),
    (200, "Unhealthy", "high"),
    (300, "Very Unhealthy", "very_high"),
    (500, "Hazardous", "severe"),
]

# Piecewise breakpoints in ug/m3 used solely to rank the dominant pollutant deterministically.
# Based on US EPA AQI 2024 PM2.5 and standard gaseous concentration equivalents (at 25C, 1 atm).
_POLLUTANT_SUBINDEX_BREAKPOINTS: dict[str, list[tuple[float, float, int, int]]] = {
    "PM2.5": [
        (0.0, 9.0, 0, 50),
        (9.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 125.4, 151, 200),
        (125.5, 225.4, 201, 300),
        (225.5, 500.0, 301, 500),
    ],
    "PM10": [
        (0.0, 54.0, 0, 50),
        (55.0, 154.0, 51, 100),
        (155.0, 254.0, 101, 150),
        (255.0, 354.0, 151, 200),
        (355.0, 424.0, 201, 300),
        (425.0, 604.0, 301, 500),
    ],
    "NO2": [
        (0.0, 100.0, 0, 50),
        (100.1, 188.0, 51, 100),
        (188.1, 677.0, 101, 150),
        (677.1, 1221.0, 151, 200),
        (1221.1, 2349.0, 201, 300),
    ],
    "O3": [
        (0.0, 106.0, 0, 50),
        (106.1, 137.0, 51, 100),
        (137.1, 167.0, 101, 150),
        (167.1, 206.0, 151, 200),
        (206.1, 392.0, 201, 300),
    ],
    "SO2": [
        (0.0, 92.0, 0, 50),
        (92.1, 196.0, 51, 100),
        (196.1, 485.0, 101, 150),
        (485.1, 796.0, 151, 200),
        (796.1, 1582.0, 201, 300),
    ],
    "CO": [
        (0.0, 5038.0, 0, 50),
        (5038.1, 10763.0, 51, 100),
        (10763.1, 14198.0, 101, 150),
        (14198.1, 17633.0, 151, 200),
        (17633.1, 34808.0, 201, 300),
    ],
}


def classify_us_aqi(us_aqi: int | None) -> tuple[AQICategory, PollutionSeverity]:
    """Map an integer US AQI value to its official category and severity label."""
    if us_aqi is None or us_aqi < 0:
        return "Unavailable", "unavailable"
    for upper, category, severity in _US_AQI_THRESHOLDS:
        if us_aqi <= upper:
            return category, severity
    return "Hazardous", "severe"


def _compute_subindex(concentration: float, breakpoints: list[tuple[float, float, int, int]]) -> float:
    """Linearly interpolate a pollutant sub-index across documented breakpoints."""
    if concentration < 0:
        return 0.0
    for c_low, c_high, i_low, i_high in breakpoints:
        if concentration <= c_high:
            span = max(c_high - c_low, 1e-6)
            return ((i_high - i_low) / span) * (concentration - c_low) + i_low
    _, _, _, max_i = breakpoints[-1]
    return float(max_i)


def identify_dominant_pollutant(readings: PollutantReadings) -> str | None:
    """Return the pollutant with the highest normalized sub-index, or None if all are missing."""
    candidates = {
        "PM2.5": readings.pm2_5,
        "PM10": readings.pm10,
        "NO2": readings.nitrogen_dioxide,
        "O3": readings.ozone,
        "SO2": readings.sulphur_dioxide,
        "CO": readings.carbon_monoxide,
    }
    scored: list[tuple[float, str]] = []
    for label, value in candidates.items():
        if value is not None:
            sub = _compute_subindex(value, _POLLUTANT_SUBINDEX_BREAKPOINTS[label])
            scored.append((sub, label))
    if not scored:
        return None
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1]


def assess_stagnation_risk(
    weather: WeatherSnapshot,
    pollutants: PollutantReadings,
) -> AtmosphericStagnationRisk:
    """Assess atmospheric stagnation from available meteorological indicators."""
    blh = weather.boundary_layer_height_m
    wind = weather.wind_speed_kmh
    humidity = weather.relative_humidity_pct
    precip = weather.precipitation_mm

    if blh is None and wind is None:
        return AtmosphericStagnationRisk(
            risk_level="unavailable",
            summary="Stagnation risk cannot be determined because wind and boundary-layer data are unavailable.",
            factors=[],
        )

    score = 0
    factors: list[str] = []

    if blh is not None:
        if blh < 250.0:
            score += 2
            factors.append(f"Shallow boundary layer ({blh:.0f} m < 250 m) restricts vertical mixing.")
        elif blh < 500.0:
            score += 1
            factors.append(f"Moderate boundary layer ({blh:.0f} m < 500 m) limits upward dispersion.")
        else:
            factors.append(f"Deep boundary layer ({blh:.0f} m >= 500 m) supports vertical dilution.")

    if wind is not None:
        if wind < 6.0:
            score += 2
            factors.append(f"Calm surface winds ({wind:.1f} km/h < 6 km/h) allow local smog buildup.")
        elif wind < 12.0:
            score += 1
            factors.append(f"Light winds ({wind:.1f} km/h < 12 km/h) provide slow horizontal clearing.")
        else:
            factors.append(f"Brisk winds ({wind:.1f} km/h >= 12 km/h) aid pollutant dispersion.")

    if humidity is not None and humidity >= 75.0:
        score += 1
        factors.append(f"High humidity ({humidity:.0f}% >= 75%) promotes winter haze particle growth.")

    if precip is not None and precip > 0.5:
        score -= 1
        factors.append(f"Active precipitation ({precip:.1f} mm) helps wash out suspended particulates.")

    if pollutants.pm2_5 is not None and pollutants.pm2_5 >= 35.5 and score >= 2:
        factors.append(f"Elevated PM2.5 ({pollutants.pm2_5:.1f} ug/m3) coincides with stagnant air.")

    if score >= 3:
        return AtmosphericStagnationRisk(
            risk_level="high",
            summary="High winter stagnation risk: shallow mixing and weak winds can trap emissions near ground level.",
            factors=factors,
        )
    if score >= 1:
        return AtmosphericStagnationRisk(
            risk_level="moderate",
            summary="Moderate stagnation risk: dispersion is partially constrained during cooler hours.",
            factors=factors,
        )
    return AtmosphericStagnationRisk(
        risk_level="low",
        summary="Low stagnation risk: atmospheric mixing and winds favor pollutant dispersion.",
        factors=factors,
    )


def _summarize_window(points: list[HourlyForecastPoint], ceiling_note: str) -> CleanAirWindow:
    """Build a CleanAirWindow summary from contiguous valid forecast points."""
    aqis = [p.us_aqi for p in points if p.us_aqi is not None]
    avg_aqi = round(sum(aqis) / len(aqis))
    max_aqi = max(aqis)
    category, _ = classify_us_aqi(avg_aqi)
    return CleanAirWindow(
        start_time=points[0].time,
        end_time=points[-1].time,
        average_us_aqi=avg_aqi,
        max_us_aqi=max_aqi,
        category=category,
        note=ceiling_note,
    )


def find_clean_air_windows(
    forecast: list[HourlyForecastPoint],
    max_windows: int = 3,
) -> list[CleanAirWindow]:
    """Rank relative lower-pollution windows using AQI and available pollutant forecasts."""
    valid_points = [point for point in forecast if point.us_aqi is not None]
    if not valid_points:
        return []

    min_aqi = min(point.us_aqi for point in valid_points if point.us_aqi is not None)
    threshold = (
        min(100, max(min_aqi + 20, round(min_aqi * 1.25)))
        if min_aqi <= 100
        else min_aqi + 25
    )
    pollutant_fields = (("PM2.5", "pm2_5"), ("PM10", "pm10"), ("NO2", "nitrogen_dioxide"), ("Ozone", "ozone"))
    baseline: dict[str, float] = {
        label: sum(value for point in forecast if (value := getattr(point, field)) is not None)
        / sum(getattr(point, field) is not None for point in forecast)
        for label, field in pollutant_fields
        if any(getattr(point, field) is not None for point in forecast)
    }
    baseline_aqi = sum(point.us_aqi for point in valid_points if point.us_aqi is not None) / len(valid_points)

    def relative_score(points: list[HourlyForecastPoint]) -> float:
        ratios = [
            (sum(point.us_aqi for point in points if point.us_aqi is not None) / len(points)) / max(baseline_aqi, 1.0)
        ]
        for label, field in pollutant_fields:
            if label in baseline:
                values = [getattr(point, field) for point in points if getattr(point, field) is not None]
                if values:
                    ratios.append((sum(values) / len(values)) / max(baseline[label], 0.01))
        return sum(ratios) / len(ratios)

    def explain(points: list[HourlyForecastPoint]) -> str:
        average_aqi = round(sum(point.us_aqi for point in points if point.us_aqi is not None) / len(points))
        aqi_comparison = (
            f"US AQI remains elevated at {average_aqi} (48-hour mean {round(baseline_aqi)})"
            if average_aqi > 100
            else f"US AQI {average_aqi} vs {round(baseline_aqi)} 48-hour mean"
        )
        comparisons = [aqi_comparison]
        for label, field in pollutant_fields:
            values = [getattr(point, field) for point in points if getattr(point, field) is not None]
            if values and label in baseline:
                mean_value = sum(values) / len(values)
                direction = "lower" if mean_value < baseline[label] else "not lower"
                comparisons.append(f"{label} {mean_value:.1f} {direction} than {baseline[label]:.1f} forecast mean")
        return "Relative comparison: " + "; ".join(comparisons) + ". Forecast conditions are not guaranteed safe."

    runs: list[list[HourlyForecastPoint]] = []
    current_run: list[HourlyForecastPoint] = []
    for point in forecast:
        if point.us_aqi is not None and point.us_aqi <= threshold:
            current_run.append(point)
        else:
            if len(current_run) >= 2:
                runs.append(current_run)
            current_run = []
    if len(current_run) >= 2:
        runs.append(current_run)

    if not runs:
        best_single = sorted(valid_points, key=lambda point: (relative_score([point]), point.time))[:max_windows]
        return [
            _summarize_window([point], explain([point]))
            for point in sorted(best_single, key=lambda item: item.time)
        ]

    chunks: list[list[HourlyForecastPoint]] = []
    for run in runs:
        for index in range(0, len(run), 6):
            segment = run[index : index + 6]
            if len(segment) >= 2:
                chunks.append(segment)
    if not chunks:
        chunks = runs

    ranked = sorted(chunks, key=lambda segment: (relative_score(segment), -len(segment), segment[0].time))[:max_windows]
    ranked.sort(key=lambda segment: segment[0].time)
    return [_summarize_window(segment, explain(segment)) for segment in ranked]
