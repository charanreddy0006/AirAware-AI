import { useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError, fetchAirQuality } from "../api/client";
import type { AirQualityReport, LocationResult } from "../types/airQuality";
import {
  loadTelemetrySnapshot,
  markTelemetryReportStale,
  mergeTelemetryReports,
  expireTelemetryReport,
  saveTelemetrySnapshot,
  TELEMETRY_SNAPSHOT_MAX_AGE_MS,
  telemetrySnapshotKey,
  telemetrySnapshotStorageKey,
} from "../utils/telemetrySnapshot";

const LOCATION_STORAGE_KEY = "airaware:last-location:v1";
const PROVIDER_COOLDOWN_STORAGE_KEY = "airaware:open-meteo-cooldown-until:v1";

function readProviderCooldownDeadline(): number | null {
  try {
    const raw = window.localStorage.getItem(PROVIDER_COOLDOWN_STORAGE_KEY);
    if (raw === null || !/^[0-9]+$/.test(raw)) {
      if (raw !== null) window.localStorage.removeItem(PROVIDER_COOLDOWN_STORAGE_KEY);
      return null;
    }
    const stored = Number(raw);
    if (!Number.isSafeInteger(stored) || stored <= Date.now() || stored > 8_640_000_000_000_000) {
      window.localStorage.removeItem(PROVIDER_COOLDOWN_STORAGE_KEY);
      return null;
    }
    return stored;
  } catch {
    return null;
  }
}

function persistProviderCooldownDeadline(deadline: number | null): void {
  try {
    if (deadline === null) window.localStorage.removeItem(PROVIDER_COOLDOWN_STORAGE_KEY);
    else if (Number.isSafeInteger(deadline) && deadline > Date.now() && deadline <= 8_640_000_000_000_000) {
      window.localStorage.setItem(PROVIDER_COOLDOWN_STORAGE_KEY, String(deadline));
    }
  } catch {
    // A disabled or full browser storage must not block dashboard use.
  }
}

export const DEFAULT_LOCATION: LocationResult = {
  name: "New Delhi",
  latitude: 28.6139,
  longitude: 77.209,
  country: "India",
  admin1: "Delhi",
  timezone: "Asia/Kolkata",
};

function loadInitialLocation(): LocationResult {
  try {
    const raw = window.localStorage.getItem(LOCATION_STORAGE_KEY);
    if (!raw) return DEFAULT_LOCATION;
    const parsed = JSON.parse(raw) as Partial<LocationResult>;
    if (
      typeof parsed.latitude === "number" && Number.isFinite(parsed.latitude)
      && parsed.latitude >= -90 && parsed.latitude <= 90
      && typeof parsed.longitude === "number" && Number.isFinite(parsed.longitude)
      && parsed.longitude >= -180 && parsed.longitude <= 180
      && typeof parsed.name === "string" && parsed.name.trim().length > 0
      && (parsed.timezone === undefined || typeof parsed.timezone === "string")
    ) {
      return {
        name: parsed.name,
        latitude: parsed.latitude,
        longitude: parsed.longitude,
        country: parsed.country ?? null,
        admin1: parsed.admin1 ?? null,
        timezone: parsed.timezone ?? "auto",
      };
    }
  } catch {
    // Fall back to default location
  }
  return DEFAULT_LOCATION;
}

export function useAirQualityDashboard() {
  const [initialDashboard] = useState(() => {
    const initialLocation = loadInitialLocation();
    const snapshot = loadTelemetrySnapshot(initialLocation);
    return {
      location: initialLocation,
      report: snapshot.report,
      snapshotExpired: snapshot.expired,
      cooldownDeadline: readProviderCooldownDeadline(),
    };
  });
  const [location, setLocation] = useState<LocationResult>(initialDashboard.location);
  const [report, setReport] = useState<AirQualityReport | null>(initialDashboard.report);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [snapshotExpired, setSnapshotExpired] = useState(initialDashboard.snapshotExpired);
  const [stale, setStale] = useState(initialDashboard.report !== null && !initialDashboard.snapshotExpired);
  const [refreshFailed, setRefreshFailed] = useState(false);
  const [rateLimited, setRateLimited] = useState(initialDashboard.cooldownDeadline !== null);
  const [retryAllowed, setRetryAllowed] = useState(initialDashboard.cooldownDeadline === null);
  const [lastUpdated, setLastUpdated] = useState<string | null>(
    latestSuccessfulTimestamp(initialDashboard.report),
  );
  const [refreshTick, setRefreshTick] = useState<number>(0);
  const requestPending = useRef(false);
  const reportKeyRef = useRef(telemetrySnapshotKey(initialDashboard.location));
  const retryTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const telemetryExpiryTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reportRef = useRef(report);
  reportRef.current = report;

  const clearRetryTimer = useCallback(() => {
    if (retryTimer.current !== null) clearTimeout(retryTimer.current);
    retryTimer.current = null;
  }, []);

  const scheduleRetry = useCallback((delaySeconds: number, persist = true) => {
    clearRetryTimer();
    const safeDelay = Number.isFinite(delaySeconds) && delaySeconds >= 0 ? delaySeconds : 180;
    const requestedDeadline = Date.now() + safeDelay * 1000;
    const deadline = Number.isFinite(requestedDeadline)
      ? Math.min(8_640_000_000_000_000, Math.ceil(requestedDeadline))
      : 8_640_000_000_000_000;
    if (persist) persistProviderCooldownDeadline(deadline);
    setRetryAllowed(false);

    const updateAvailability = () => {
      const remaining = deadline - Date.now();
      if (remaining <= 0) {
        retryTimer.current = null;
        persistProviderCooldownDeadline(null);
        setRetryAllowed(true);
        return;
      }
      retryTimer.current = setTimeout(
        updateAvailability,
        Math.min(remaining, 2_147_483_647)
      );
    };
    updateAvailability();
  }, [clearRetryTimer]);

  const selectLocation = useCallback((next: LocationResult) => {
    setLocation(next);
    reportKeyRef.current = telemetrySnapshotKey(next);
    const snapshot = loadTelemetrySnapshot(next);
    const restored = snapshot.report;
    reportRef.current = restored;
    setReport(restored);
    setSnapshotExpired(snapshot.expired);
    setStale(restored !== null && !snapshot.expired);
    setRefreshFailed(false);
    setRateLimited(false);
    setError(snapshot.expired ? expiredSnapshotMessage() : null);
    setLastUpdated(latestSuccessfulTimestamp(restored));
    try {
      window.localStorage.setItem(LOCATION_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage quota errors
    }
  }, []);

  const refresh = useCallback(() => {
    if (requestPending.current || !retryAllowed) return;
    requestPending.current = true;
    setRefreshTick((tick) => tick + 1);
  }, [retryAllowed]);

  useEffect(() => () => clearRetryTimer(), [clearRetryTimer]);

  useEffect(() => {
    if (telemetryExpiryTimer.current !== null) clearTimeout(telemetryExpiryTimer.current);
    telemetryExpiryTimer.current = null;
    if (!report) return;
    const provenances = [
      report.current_provenance,
      report.forecast_provenance,
      report.weather_provenance,
    ];
    const deadlines = provenances.flatMap((source) => {
      if (!source || source.is_available === false || !source.fetched_at) return [];
      const fetchedAt = Date.parse(source.fetched_at);
      return Number.isFinite(fetchedAt)
        ? [fetchedAt + TELEMETRY_SNAPSHOT_MAX_AGE_MS + 1]
        : [];
    });
    if (deadlines.length === 0) return;
    const delay = Math.max(0, Math.min(...deadlines) - Date.now());
    telemetryExpiryTimer.current = setTimeout(() => {
      const current = reportRef.current;
      if (!current) return;
      const result = expireTelemetryReport(current);
      if (!result.expired) return;
      reportRef.current = result.report;
      setReport(result.report);
      setSnapshotExpired(true);
      setStale(true);
      setError(expiredSnapshotMessage());
      setLastUpdated(latestSuccessfulTimestamp(result.report));
      saveTelemetrySnapshot(location, result.report);
    }, delay);
    return () => {
      if (telemetryExpiryTimer.current !== null) clearTimeout(telemetryExpiryTimer.current);
      telemetryExpiryTimer.current = null;
    };
  }, [location, report]);

  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key === telemetrySnapshotStorageKey(location)) {
        const snapshot = loadTelemetrySnapshot(location);
        const restored = snapshot.report;
        if (restored) {
          reportRef.current = restored;
          setReport(restored);
          setSnapshotExpired(snapshot.expired);
          setStale(!snapshot.expired);
          setRefreshFailed(false);
          setLastUpdated(latestSuccessfulTimestamp(restored));
          setError(snapshot.expired ? expiredSnapshotMessage() : null);
        }
        return;
      }
      if (event.key === PROVIDER_COOLDOWN_STORAGE_KEY) {
        const deadline = readProviderCooldownDeadline();
        if (deadline !== null) {
          setRateLimited(true);
          scheduleRetry((deadline - Date.now()) / 1000, false);
        } else {
          clearRetryTimer();
          setRetryAllowed(true);
        }
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [clearRetryTimer, location, scheduleRetry]);

  useEffect(() => {
    const cooldownDeadline = readProviderCooldownDeadline();
    if (cooldownDeadline !== null) {
      setRateLimited(true);
      setError(isReportExpired(reportRef.current)
        ? expiredSnapshotMessage()
        : "Open-Meteo is temporarily rate-limiting environmental data requests.");
      setLoading(false);
      scheduleRetry((cooldownDeadline - Date.now()) / 1000, false);
      return () => clearRetryTimer();
    }
    persistProviderCooldownDeadline(null);

    const controller = new AbortController();
    requestPending.current = true;
    setLoading(true);
    setError(isReportExpired(reportRef.current) ? expiredSnapshotMessage() : null);

    fetchAirQuality(location, controller.signal)
      .then(({ report: data, rateLimited: providerRateLimited, retryAfterSeconds }) => {
        if (controller.signal.aborted) return;
        const previous = reportKeyRef.current === telemetrySnapshotKey(location)
          ? reportRef.current
          : null;
        const merged = mergeTelemetryReports(previous, data);
        reportRef.current = merged;
        setReport(merged);
        const hasExpiredSource = Boolean(
          merged.current_provenance.is_expired
          || merged.forecast_provenance.is_expired
          || merged.weather_provenance?.is_expired
        );
        setSnapshotExpired(hasExpiredSource);
        saveTelemetrySnapshot(location, merged);
        setRefreshFailed(false);
        const latestSuccessfulFetch = latestSuccessfulTimestamp(merged);
        setLastUpdated(latestSuccessfulFetch);
        const isStale = Boolean(
          merged.current_provenance.is_stale || merged.weather_provenance?.is_stale
        );
        setRateLimited(providerRateLimited);
        if (providerRateLimited) {
          scheduleRetry(retryAfterSeconds ?? 180);
        } else {
          clearRetryTimer();
          persistProviderCooldownDeadline(null);
          setRetryAllowed(true);
        }
        setStale(isStale);
        setError(hasExpiredSource
          ? expiredSnapshotMessage()
          : providerRateLimited
          ? merged.current_provenance.is_available === false
            ? "Open-Meteo is rate-limiting air-quality data. AQI and pollutant readings are unavailable; any displayed weather is separately labeled."
            : "Open-Meteo is temporarily rate-limiting requests. Cached or unavailable sources are labeled separately."
          : merged.current_provenance.is_available === false
            ? "Air-quality readings are unavailable. Any displayed weather data is separately attributed."
            : isStale
              ? "Open-Meteo is temporarily unavailable. Showing the last successful source retrievals with their timestamps."
              : null);
        setLoading(false);
        requestPending.current = false;
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        const message =
          err instanceof ApiClientError
            ? err.message
            : "Unable to connect to the AirAware AI backend. Ensure FastAPI is running.";
        setError(message);
        const isRateLimited = err instanceof ApiClientError && err.rateLimited;
        const retainedReport = reportRef.current
          ? markTelemetryReportStale(reportRef.current, isRateLimited)
          : null;
        reportRef.current = retainedReport;
        setReport(retainedReport);
        setSnapshotExpired(Boolean(
          retainedReport?.current_provenance.is_expired
          || retainedReport?.forecast_provenance.is_expired
          || retainedReport?.weather_provenance?.is_expired
        ));
        if (retainedReport) saveTelemetrySnapshot(location, retainedReport);
        setRateLimited(isRateLimited);
        if (isRateLimited) {
          scheduleRetry(err.retryAfterSeconds ?? 180);
        } else {
          clearRetryTimer();
          if (!isRateLimited) persistProviderCooldownDeadline(null);
          setRetryAllowed(true);
        }
        setLastUpdated(latestSuccessfulTimestamp(retainedReport));
        setRefreshFailed(retainedReport !== null);
        setStale(retainedReport !== null);
        setLoading(false);
        requestPending.current = false;
      });

    return () => controller.abort();
  }, [clearRetryTimer, location, refreshTick, scheduleRetry]);

  return {
    location,
    report,
    loading,
    error,
    stale,
    refreshFailed,
    rateLimited,
    retryAllowed,
    lastUpdated,
    snapshotExpired,
    selectLocation,
    refresh,
  };
}

function expiredSnapshotMessage(): string {
  return "Saved environmental data is older than the display limit and has expired. Its readings are unavailable until a refresh succeeds.";
}

function isReportExpired(report: AirQualityReport | null): boolean {
  return Boolean(
    report?.current_provenance.is_expired
    || report?.forecast_provenance.is_expired
    || report?.weather_provenance?.is_expired
  );
}

function latestSuccessfulTimestamp(report: AirQualityReport | null): string | null {
  if (!report) return null;
  const timestamps = [
    report.current_provenance.fetched_at,
    report.weather_provenance?.fetched_at,
  ].filter((value): value is string => Boolean(value));
  return timestamps.sort((left, right) => Date.parse(right) - Date.parse(left))[0] ?? null;
}
