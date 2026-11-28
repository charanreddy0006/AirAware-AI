import type {
  AirQualityReport,
  DataProvenance,
  HourlyForecastPoint,
  LocationResult,
} from "../types/airQuality";

const STORAGE_PREFIX = "airaware:telemetry:last-good:v1:";
const MAX_STORED_LOCATIONS = 12;
const DEFAULT_MAX_AGE_HOURS = 24;
const MAX_CONFIGURED_AGE_HOURS = 24 * 7;

function configuredSnapshotMaxAgeMs(): number {
  const configuredHours = Number(import.meta.env.VITE_TELEMETRY_CACHE_MAX_AGE_HOURS);
  const hours = Number.isFinite(configuredHours)
    && configuredHours >= 1
    && configuredHours <= MAX_CONFIGURED_AGE_HOURS
    ? configuredHours
    : DEFAULT_MAX_AGE_HOURS;
  return hours * 60 * 60 * 1000;
}

export const TELEMETRY_SNAPSHOT_MAX_AGE_MS = configuredSnapshotMaxAgeMs();

type Source = "air_quality" | "weather";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isOptionalNumber(value: unknown): value is number | null {
  return value === null || (typeof value === "number" && Number.isFinite(value));
}

function isOptionalText(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

function isProvenance(value: unknown): value is DataProvenance {
  if (!isRecord(value)) return false;
  const dataKinds = new Set(["modeled_estimate", "forecast", "station_observation"]);
  return (
    typeof value.provider === "string" &&
    typeof value.data_kind === "string" && dataKinds.has(value.data_kind) &&
    isOptionalText(value.observed_at) &&
    isOptionalText(value.fetched_at) &&
    typeof value.is_cached === "boolean" &&
    (value.is_available === undefined || typeof value.is_available === "boolean") &&
    (value.is_stale === undefined || typeof value.is_stale === "boolean") &&
    (value.is_expired === undefined || typeof value.is_expired === "boolean") &&
    (value.rate_limited === undefined || typeof value.rate_limited === "boolean") &&
    typeof value.station_note === "string" &&
    (value.observed_at === null || Number.isFinite(Date.parse(value.observed_at))) &&
    (value.fetched_at === null || Number.isFinite(Date.parse(value.fetched_at)))
  );
}

function isAirQualityReport(value: unknown): value is AirQualityReport {
  if (!isRecord(value) || !isRecord(value.location) || !isRecord(value.pollutants)
    || !isRecord(value.weather) || !isRecord(value.stagnation_risk)) return false;
  const location = value.location;
  const pollutants = value.pollutants;
  const weather = value.weather;
  const risk = value.stagnation_risk;
  const pollutantFields = ["pm2_5", "pm10", "nitrogen_dioxide", "sulphur_dioxide", "ozone", "carbon_monoxide"];
  const weatherFields = ["temperature_c", "relative_humidity_pct", "wind_speed_kmh", "wind_direction_deg", "surface_pressure_hpa", "boundary_layer_height_m", "precipitation_mm"];
  const aqForecastFields = ["us_aqi", "european_aqi", "pm2_5", "pm10", "nitrogen_dioxide", "ozone"];
  const weatherForecastFields = ["temperature_c", "wind_speed_kmh", "boundary_layer_height_m"];
  const forecastFields = ["us_aqi", "european_aqi", "pm2_5", "pm10", "nitrogen_dioxide", "ozone", "temperature_c", "wind_speed_kmh", "boundary_layer_height_m"];
  const severities = new Set(["minimal", "moderate", "elevated", "high", "very_high", "severe", "unavailable"]);
  const categories = new Set([
    "Good", "Moderate", "Unhealthy for Sensitive Groups", "Unhealthy",
    "Very Unhealthy", "Hazardous", "Unavailable",
  ]);
  const validShape = (
    typeof location.name === "string" &&
    typeof location.latitude === "number" && Number.isFinite(location.latitude) &&
    typeof location.longitude === "number" && Number.isFinite(location.longitude) &&
    typeof location.timezone === "string" &&
    typeof value.category === "string" && categories.has(value.category) &&
    typeof value.severity === "string" && severities.has(value.severity) &&
    (value.current_us_aqi === null || (typeof value.current_us_aqi === "number" && Number.isFinite(value.current_us_aqi))) &&
    (value.current_european_aqi === null || (typeof value.current_european_aqi === "number" && Number.isFinite(value.current_european_aqi))) &&
    (value.dominant_pollutant === null || typeof value.dominant_pollutant === "string") &&
    pollutantFields.every((field) => isOptionalNumber(pollutants[field])) &&
    weatherFields.every((field) => isOptionalNumber(weather[field])) &&
    typeof risk.risk_level === "string" && typeof risk.summary === "string" && Array.isArray(risk.factors) &&
    risk.factors.every((item) => typeof item === "string") &&
    Array.isArray(value.hourly_forecast) && value.hourly_forecast.every((point: unknown) =>
      isRecord(point) && typeof point.time === "string" &&
      typeof point.category === "string" && categories.has(point.category) &&
      forecastFields.every((field) => isOptionalNumber(point[field]))
    ) &&
    Array.isArray(value.clean_air_windows) && value.clean_air_windows.every((window: unknown) =>
      isRecord(window) && typeof window.start_time === "string" && typeof window.end_time === "string" &&
      typeof window.category === "string" && categories.has(window.category) && typeof window.note === "string" &&
      isOptionalNumber(window.average_us_aqi) && isOptionalNumber(window.max_us_aqi)
    ) &&
    isProvenance(value.current_provenance) &&
    isProvenance(value.forecast_provenance) &&
    (value.weather_provenance === undefined || value.weather_provenance === null || isProvenance(value.weather_provenance)) &&
    typeof value.health_disclaimer === "string"
  );
  if (!validShape) return false;
  const current = value.current_provenance as DataProvenance;
  const forecast = value.forecast_provenance as DataProvenance;
  const weatherSource = value.weather_provenance as DataProvenance | null | undefined;
  if ([current, forecast, weatherSource].some((source) => source?.is_expired && source.is_available !== false)) {
    return false;
  }
  if (current.is_available !== false && !current.fetched_at) return false;
  if (forecast.is_available !== false && !forecast.fetched_at) return false;
  if (weatherSource?.is_available !== false && weatherSource && !weatherSource.fetched_at) return false;
  if (current.is_available === false && (
    value.current_us_aqi !== null || value.current_european_aqi !== null
    || value.category !== "Unavailable" || value.severity !== "unavailable"
    || value.dominant_pollutant !== null
    || pollutantFields.some((field) => pollutants[field] !== null)
  )) return false;
  const hourly = value.hourly_forecast as unknown[];
  if (forecast.is_available === false && hourly.some((point: unknown) =>
    isRecord(point) && aqForecastFields.some((field) => point[field] !== null)
  )) return false;
  if (weatherSource?.is_available === false && (
    weatherFields.some((field) => weather[field] !== null)
    || risk.risk_level !== "unavailable"
    || hourly.some((point: unknown) =>
      isRecord(point) && weatherForecastFields.some((field) => point[field] !== null)
    )
  )) return false;
  if (!weatherSource && (
    weatherFields.some((field) => weather[field] !== null)
    || hourly.some((point: unknown) =>
      isRecord(point) && weatherForecastFields.some((field) => point[field] !== null)
    )
  )) return false;
  return true;
}

function normalizedCoordinate(value: number): string {
  return value.toFixed(4);
}

export function telemetrySnapshotKey(location: Pick<LocationResult, "latitude" | "longitude" | "timezone">): string {
  return [
    normalizedCoordinate(location.latitude),
    normalizedCoordinate(location.longitude),
    (location.timezone || "auto").trim() || "auto",
  ].join(":");
}

function sourceIsExpired(provenance: DataProvenance | null | undefined, now: number): boolean {
  if (!provenance || provenance.is_available === false) return false;
  if (!provenance.fetched_at) return true;
  const fetchedAt = Date.parse(provenance.fetched_at);
  return !Number.isFinite(fetchedAt)
    || fetchedAt > now + 5 * 60 * 1000
    || now - fetchedAt > TELEMETRY_SNAPSHOT_MAX_AGE_MS;
}

function expiredProvenance(provenance: DataProvenance): DataProvenance {
  const maxAgeHours = TELEMETRY_SNAPSHOT_MAX_AGE_MS / 3_600_000;
  return {
    ...provenance,
    is_available: false,
    is_cached: true,
    is_stale: true,
    is_expired: true,
    station_note: `Saved telemetry is older than the ${maxAgeHours}-hour display limit and has expired. Refresh to retrieve provider data.`,
  };
}

function expireSourceData(report: AirQualityReport, now: number): AirQualityReport {
  const result = cloneReport(report);
  if (sourceIsExpired(result.current_provenance, now)) {
    result.current_us_aqi = null;
    result.current_european_aqi = null;
    result.category = "Unavailable";
    result.severity = "unavailable";
    result.dominant_pollutant = null;
    result.pollutants = {
      pm2_5: null, pm10: null, nitrogen_dioxide: null,
      sulphur_dioxide: null, ozone: null, carbon_monoxide: null,
    };
    result.current_provenance = expiredProvenance(result.current_provenance);
  }
  if (sourceIsExpired(result.forecast_provenance, now)) {
    result.hourly_forecast = result.hourly_forecast.map((point) => ({
      ...point,
      us_aqi: null, european_aqi: null, category: "Unavailable",
      pm2_5: null, pm10: null, nitrogen_dioxide: null, ozone: null,
    }));
    result.clean_air_windows = [];
    result.forecast_provenance = expiredProvenance(result.forecast_provenance);
  }
  if (sourceIsExpired(result.weather_provenance, now) && result.weather_provenance) {
    result.weather = {
      temperature_c: null, relative_humidity_pct: null, wind_speed_kmh: null,
      wind_direction_deg: null, surface_pressure_hpa: null,
      boundary_layer_height_m: null, precipitation_mm: null,
    };
    result.stagnation_risk = {
      risk_level: "unavailable",
      summary: "Weather telemetry has expired and is unavailable until refreshed.",
      factors: [],
    };
    result.hourly_forecast = result.hourly_forecast.map((point) => ({
      ...point,
      temperature_c: null, wind_speed_kmh: null, boundary_layer_height_m: null,
    }));
    result.weather_provenance = expiredProvenance(result.weather_provenance);
  }
  return result;
}

export function expireTelemetryReport(report: AirQualityReport, now = Date.now()): {
  report: AirQualityReport;
  expired: boolean;
} {
  const expiredReport = expireSourceData(report, now);
  return {
    report: expiredReport,
    expired: Boolean(
      expiredReport.current_provenance.is_expired
      || expiredReport.forecast_provenance.is_expired
      || expiredReport.weather_provenance?.is_expired
    ),
  };
}

export function telemetrySnapshotStorageKey(location: Pick<LocationResult, "latitude" | "longitude" | "timezone">): string {
  return `${STORAGE_PREFIX}${encodeURIComponent(telemetrySnapshotKey(location))}`;
}

function cloneReport(report: AirQualityReport): AirQualityReport {
  return JSON.parse(JSON.stringify(report)) as AirQualityReport;
}

function asStale(provenance: DataProvenance | null | undefined): DataProvenance | null | undefined {
  if (!provenance || provenance.is_available === false) return provenance;
  return { ...provenance, is_cached: true, is_stale: true };
}

function sourceAvailable(report: AirQualityReport, source: Source): boolean {
  const provenance = source === "air_quality" ? report.current_provenance : report.weather_provenance;
  return Boolean(provenance && provenance.is_available !== false && provenance.fetched_at);
}

function incomingIsAtLeastAsRecent(
  previous: AirQualityReport,
  incoming: AirQualityReport,
  source: Source,
): boolean {
  if (!sourceAvailable(incoming, source)) return false;
  const nextProvenance = (source === "air_quality"
    ? incoming.current_provenance
    : incoming.weather_provenance)!;
  const previousProvenance = source === "air_quality"
    ? previous.current_provenance
    : previous.weather_provenance;
  const next = Date.parse(nextProvenance.fetched_at ?? "");
  if (!Number.isFinite(next)) return false;
  const old = Date.parse(previousProvenance?.fetched_at ?? "");
  if (!Number.isFinite(old)) return true;
  return next >= old;
}

function withSourceStatus(
  sourceReport: AirQualityReport,
  incoming: AirQualityReport,
  source: Source,
  usePrevious: boolean,
): AirQualityReport {
  if (!usePrevious) return sourceReport;
  const report = cloneReport(sourceReport);
  if (source === "air_quality") {
    report.current_provenance = {
      ...report.current_provenance,
      is_cached: true,
      is_stale: true,
      rate_limited: incoming.current_provenance.rate_limited,
    };
    report.forecast_provenance = {
      ...report.forecast_provenance,
      is_cached: true,
      is_stale: true,
      rate_limited: incoming.forecast_provenance.rate_limited,
    };
  } else if (report.weather_provenance) {
    report.weather_provenance = {
      ...report.weather_provenance,
      is_cached: true,
      is_stale: true,
      rate_limited: incoming.weather_provenance?.rate_limited,
    };
  }
  return report;
}

function mergeForecast(
  aqPoints: HourlyForecastPoint[],
  weatherPoints: HourlyForecastPoint[],
): HourlyForecastPoint[] {
  const aqByTime = new Map(aqPoints.map((point) => [point.time, point]));
  const weatherByTime = new Map(weatherPoints.map((point) => [point.time, point]));
  const times = [...new Set([...aqByTime.keys(), ...weatherByTime.keys()])].sort();
  return times.map((time) => {
    const aq = aqByTime.get(time);
    const weather = weatherByTime.get(time);
    return {
      time,
      us_aqi: aq?.us_aqi ?? null,
      european_aqi: aq?.european_aqi ?? null,
      category: aq?.category ?? "Unavailable",
      pm2_5: aq?.pm2_5 ?? null,
      pm10: aq?.pm10 ?? null,
      nitrogen_dioxide: aq?.nitrogen_dioxide ?? null,
      ozone: aq?.ozone ?? null,
      temperature_c: weather?.temperature_c ?? null,
      wind_speed_kmh: weather?.wind_speed_kmh ?? null,
      boundary_layer_height_m: weather?.boundary_layer_height_m ?? null,
    };
  });
}

export function mergeTelemetryReports(
  previous: AirQualityReport | null,
  incoming: AirQualityReport,
): AirQualityReport {
  if (!previous) return expireSourceData(cloneReport(incoming), Date.now());
  const useIncomingAq = incomingIsAtLeastAsRecent(previous, incoming, "air_quality");
  const useIncomingWeather = incomingIsAtLeastAsRecent(previous, incoming, "weather");
  const aqSource = withSourceStatus(useIncomingAq ? incoming : previous, incoming, "air_quality", !useIncomingAq);
  const weatherSource = withSourceStatus(useIncomingWeather ? incoming : previous, incoming, "weather", !useIncomingWeather);
  return expireSourceData({
    ...incoming,
    current_us_aqi: aqSource.current_us_aqi,
    current_european_aqi: aqSource.current_european_aqi,
    category: aqSource.category,
    severity: aqSource.severity,
    dominant_pollutant: aqSource.dominant_pollutant,
    pollutants: aqSource.pollutants,
    current_provenance: aqSource.current_provenance,
    forecast_provenance: aqSource.forecast_provenance,
    clean_air_windows: aqSource.clean_air_windows,
    weather: weatherSource.weather,
    stagnation_risk: weatherSource.stagnation_risk,
    weather_provenance: weatherSource.weather_provenance,
    hourly_forecast: mergeForecast(aqSource.hourly_forecast, weatherSource.hourly_forecast),
  }, Date.now());
}

export function markTelemetryReportStale(
  report: AirQualityReport,
  rateLimited: boolean,
): AirQualityReport {
  const stale = cloneReport(report);
  if (stale.current_provenance.is_available !== false) {
    stale.current_provenance = {
      ...stale.current_provenance,
      is_cached: true,
      is_stale: true,
      rate_limited: rateLimited,
    };
    stale.forecast_provenance = {
      ...stale.forecast_provenance,
      is_cached: true,
      is_stale: true,
      rate_limited: rateLimited,
    };
  }
  if (stale.weather_provenance?.is_available !== false && stale.weather_provenance) {
    stale.weather_provenance = {
      ...stale.weather_provenance,
      is_cached: true,
      is_stale: true,
      rate_limited: rateLimited,
    };
  }
  return stale;
}

export function restoreTelemetrySnapshot(
  location: LocationResult,
  value: unknown,
  now = Date.now(),
): AirQualityReport | null {
  if (!isRecord(value) || value.key !== telemetrySnapshotKey(location) || !isAirQualityReport(value.report)) {
    return null;
  }
  const storedReport = value.report;
  const latitudeDifference = Math.abs(storedReport.location.latitude - location.latitude);
  const longitudeDifference = Math.abs(storedReport.location.longitude - location.longitude);
  if (
    storedReport.location.name !== location.name
    || latitudeDifference > 0.15
    || longitudeDifference > 0.15
    || (location.timezone !== "auto" && storedReport.location.timezone !== location.timezone)
  ) return null;
  const report = cloneReport(storedReport);
  report.location = { ...report.location, name: location.name };
  report.current_provenance = asStale(report.current_provenance)!;
  report.forecast_provenance = asStale(report.forecast_provenance)!;
  report.weather_provenance = asStale(report.weather_provenance);
  return expireSourceData(report, now);
}

export interface LoadedTelemetrySnapshot {
  report: AirQualityReport | null;
  expired: boolean;
}

export function loadTelemetrySnapshot(location: LocationResult, now = Date.now()): LoadedTelemetrySnapshot {
  try {
    const storageKey = telemetrySnapshotStorageKey(location);
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) return { report: null, expired: false };
    const restored = restoreTelemetrySnapshot(location, JSON.parse(raw) as unknown, now);
    if (!restored) {
      window.localStorage.removeItem(storageKey);
      return { report: null, expired: false };
    }
    const expired = [
      restored.current_provenance,
      restored.forecast_provenance,
      restored.weather_provenance,
    ].some((source) => source?.is_expired === true);
    return { report: restored, expired };
  } catch {
    try {
      window.localStorage.removeItem(telemetrySnapshotStorageKey(location));
    } catch {
      // Ignore storage access failures.
    }
    return { report: null, expired: false };
  }
}

export function saveTelemetrySnapshot(location: LocationResult, report: AirQualityReport): void {
  try {
    const key = telemetrySnapshotStorageKey(location);
    const oldEntries: { key: string; savedAt: number }[] = [];
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const storedKey = window.localStorage.key(index);
      if (!storedKey?.startsWith(STORAGE_PREFIX) || storedKey === key) continue;
      let savedAt = 0;
      try {
        const value: unknown = JSON.parse(window.localStorage.getItem(storedKey) ?? "null");
        if (isRecord(value) && typeof value.saved_at === "number" && Number.isFinite(value.saved_at)) {
          savedAt = value.saved_at;
        }
      } catch {
        // Invalid entries are oldest and will be removed first when the store is full.
      }
      oldEntries.push({ key: storedKey, savedAt });
    }
    oldEntries.sort((left, right) => left.savedAt - right.savedAt);
    while (oldEntries.length >= MAX_STORED_LOCATIONS) {
      const oldest = oldEntries.shift();
      if (oldest) window.localStorage.removeItem(oldest.key);
    }
    window.localStorage.setItem(key, JSON.stringify({
      key: telemetrySnapshotKey(location),
      saved_at: Date.now(),
      report,
    }));
  } catch {
    // Storage may be disabled or full; the live dashboard remains usable.
  }
}

export function validateTelemetryResponse(
  value: unknown,
  expectedLocation?: Pick<LocationResult, "latitude" | "longitude" | "timezone" | "name">,
): AirQualityReport | null {
  if (!isAirQualityReport(value)) return null;
  if (expectedLocation) {
    const report = value as AirQualityReport;
    const distanceLat = Math.abs(report.location.latitude - expectedLocation.latitude);
    const distanceLon = Math.abs(report.location.longitude - expectedLocation.longitude);
    if (report.location.name !== expectedLocation.name || distanceLat > 0.15 || distanceLon > 0.15) {
      return null;
    }
    if (expectedLocation.timezone !== "auto" && report.location.timezone !== expectedLocation.timezone) {
      return null;
    }
  }
  return value;
}
