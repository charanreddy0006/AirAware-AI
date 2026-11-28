import { useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError, fetchAirQuality } from "../api/client";
import type { AirQualityReport, LocationResult } from "../types/airQuality";

const LOCATION_STORAGE_KEY = "airaware:last-location:v1";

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
      typeof parsed.latitude === "number" &&
      typeof parsed.longitude === "number" &&
      typeof parsed.name === "string"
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
  const [location, setLocation] = useState<LocationResult>(loadInitialLocation);
  const [report, setReport] = useState<AirQualityReport | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const [rateLimited, setRateLimited] = useState(false);
  const [retryAllowed, setRetryAllowed] = useState(true);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState<number>(0);
  const requestPending = useRef(false);
  const retryTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reportRef = useRef(report);
  reportRef.current = report;

  const clearRetryTimer = useCallback(() => {
    if (retryTimer.current !== null) clearTimeout(retryTimer.current);
    retryTimer.current = null;
  }, []);

  const scheduleRetry = useCallback((delaySeconds: number) => {
    clearRetryTimer();
    const deadline = Date.now() + Math.max(0, delaySeconds) * 1000;
    setRetryAllowed(false);

    const updateAvailability = () => {
      const remaining = deadline - Date.now();
      if (remaining <= 0) {
        retryTimer.current = null;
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
    const controller = new AbortController();
    requestPending.current = true;
    setLoading(true);
    setError(null);
    setStale(false);
    setRateLimited(false);

    fetchAirQuality(location, controller.signal)
      .then(({ report: data, rateLimited: providerRateLimited, retryAfterSeconds }) => {
        setReport(data);
        setLastUpdated(data.current_provenance.fetched_at ?? null);
        const isStale = Boolean(data.current_provenance.is_stale);
        setRateLimited(providerRateLimited);
        if (providerRateLimited) {
          scheduleRetry(retryAfterSeconds ?? 180);
        } else {
          clearRetryTimer();
          setRetryAllowed(true);
        }
        setStale(isStale);
        setError(isStale
          ? providerRateLimited
            ? "Open-Meteo is temporarily rate-limiting environmental data requests."
            : "Open-Meteo is temporarily unavailable. Showing the last successful telemetry retrieval."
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
        setRateLimited(isRateLimited);
        if (isRateLimited) {
          scheduleRetry(err.retryAfterSeconds ?? 180);
        } else {
          clearRetryTimer();
          setRetryAllowed(true);
        }
        setLastUpdated(reportRef.current?.current_provenance.fetched_at ?? null);
        setStale(report !== null);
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
    rateLimited,
    retryAllowed,
    lastUpdated,
    selectLocation,
    refresh,
  };
}
