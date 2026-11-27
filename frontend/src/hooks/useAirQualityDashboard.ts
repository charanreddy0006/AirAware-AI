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
  const [refreshTick, setRefreshTick] = useState<number>(0);
  const requestPending = useRef(false);

  const selectLocation = useCallback((next: LocationResult) => {
    setLocation(next);
    try {
      window.localStorage.setItem(LOCATION_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage quota errors
    }
  }, []);

  const refresh = useCallback(() => {
    if (requestPending.current) return;
    requestPending.current = true;
    setRefreshTick((tick) => tick + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    requestPending.current = true;
    setLoading(true);
    setError(null);
    setStale(false);

    fetchAirQuality(location, controller.signal)
      .then((data) => {
        setReport(data);
        const isStale = Boolean(data.current_provenance.is_stale);
        setStale(isStale);
        setError(isStale
          ? "Open-Meteo is temporarily unavailable. Showing the last successful telemetry retrieval."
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
        setStale(report !== null);
        setLoading(false);
        requestPending.current = false;
      });

    return () => controller.abort();
  }, [location, refreshTick]);

  return {
    location,
    report,
    loading,
    error,
    stale,
    selectLocation,
    refresh,
  };
}
