import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { fetchAirQuality } from "../api/client";
import type { AirQualityReport } from "../types/airQuality";
import {
  loadTelemetrySnapshot,
  mergeTelemetryReports,
  restoreTelemetrySnapshot,
  saveTelemetrySnapshot,
  telemetrySnapshotKey,
  telemetrySnapshotStorageKey,
} from "../utils/telemetrySnapshot";

// Recharts ResponsiveContainer relies on ResizeObserver in jsdom
class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverMock);

function buildSampleReport(overrides?: Partial<AirQualityReport>): AirQualityReport {
  return {
    location: {
      name: "New Delhi",
      latitude: 28.6139,
      longitude: 77.209,
      country: "India",
      admin1: "Delhi",
      timezone: "Asia/Kolkata",
    },
    current_us_aqi: 168,
    current_european_aqi: 92,
    category: "Unhealthy",
    severity: "high",
    dominant_pollutant: "PM2.5",
    pollutants: {
      pm2_5: 88.4,
      pm10: 142.0,
      nitrogen_dioxide: 46.2,
      sulphur_dioxide: null,
      ozone: 31.5,
      carbon_monoxide: 620.0,
    },
    weather: {
      temperature_c: 15.2,
      relative_humidity_pct: 78,
      wind_speed_kmh: 4.5,
      wind_direction_deg: 290,
      surface_pressure_hpa: 1016,
      boundary_layer_height_m: 140,
      precipitation_mm: 0,
    },
    stagnation_risk: {
      risk_level: "high",
      summary: "High winter stagnation risk: shallow mixing and weak winds.",
      factors: ["Shallow boundary layer (140 m < 250 m) restricts vertical mixing."],
    },
    clean_air_windows: [
      {
        start_time: "2026-11-27T14:00",
        end_time: "2026-11-27T16:00",
        average_us_aqi: 125,
        max_us_aqi: 132,
        category: "Unhealthy for Sensitive Groups",
        note: "Lowest relative pollution window in forecast.",
      },
    ],
    hourly_forecast: [
      {
        time: "2026-11-27T14:00",
        us_aqi: 125,
        european_aqi: 65,
        category: "Unhealthy for Sensitive Groups",
        pm2_5: 45.2,
        pm10: 80.1,
        nitrogen_dioxide: 28.0,
        ozone: 40.0,
        temperature_c: 20.0,
        wind_speed_kmh: 9.0,
        boundary_layer_height_m: 780,
      },
    ],
    current_provenance: {
      provider: "Open-Meteo Air Quality & Weather",
      data_kind: "modeled_estimate",
      observed_at: "2026-11-27T08:30",
      fetched_at: "2026-11-28T00:00:00Z",
      is_cached: false,
      station_note: "Gridded atmospheric model estimates.",
    },
    forecast_provenance: {
      provider: "Open-Meteo Air Quality & Weather",
      data_kind: "forecast",
      observed_at: "2026-11-27T08:00",
      fetched_at: "2026-11-28T00:00:00Z",
      is_cached: false,
      station_note: "48-hour model forecast.",
    },
    weather_provenance: {
      provider: "Open-Meteo Weather",
      data_kind: "modeled_estimate",
      observed_at: "2026-11-27T08:30",
      fetched_at: "2026-11-28T00:00:00Z",
      is_cached: false,
      is_stale: false,
      station_note: "Weather model estimate.",
    },
    health_disclaimer: "Informational environmental guidance only — not medical advice.",
    ...overrides,
  };
}

describe("AirAware AI Phase 3 Dashboard", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders live AQI, pollutant cards, and shows Unavailable for null pollutants", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => buildSampleReport(),
      })
    );

    render(<App />);

    expect(await screen.findByText("168")).toBeInTheDocument();
    expect(screen.getByText("Unhealthy")).toBeInTheDocument();
    expect(screen.getByText("88.4")).toBeInTheDocument();
    // SO2 is null in buildSampleReport -> must show Unavailable, never 0
    expect(screen.getByText("Unavailable")).toBeInTheDocument();
    expect(screen.getByText(/Stagnation risk: high/i)).toBeInTheDocument();
    expect(screen.getByText(/The next 48 hours/i)).toBeInTheDocument();
  });

  it("displays honest API error banner when telemetry fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        json: async () => ({
          error: {
            code: "upstream_unavailable",
            message: "Open-Meteo upstream timeout",
          },
        }),
      })
    );

    render(<App />);

    expect(
      await screen.findByText("Air Quality Data Unavailable")
    ).toBeInTheDocument();
    expect(screen.getByText("Open-Meteo upstream timeout")).toBeInTheDocument();
  });

  it("hides retry during the provider cooldown and enables it when permitted", async () => {
    vi.useFakeTimers();
    const rateLimitResponse = {
      ok: false,
      status: 503,
      headers: new Headers({ "Retry-After": "180" }),
      json: async () => ({
        error: {
          code: "upstream_unavailable",
          message: "Open-Meteo is temporarily rate-limiting environmental data requests.",
          details: { provider: "Open-Meteo Weather", rate_limited: true, retry_after_seconds: 180 },
        },
      }),
    };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(rateLimitResponse)
      .mockResolvedValueOnce({ ok: true, json: async () => buildSampleReport() });
    vi.stubGlobal("fetch", fetchMock);
    try {
      render(<App />);
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });

      expect(screen.getByText("Provider Temporarily Rate-Limited")).toBeInTheDocument();
      expect(screen.getByText(/Open-Meteo is temporarily rate-limiting requests/)).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(179_999);
      });
      expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(1);
      });
      fireEvent.click(screen.getByRole("button", { name: "Retry" }));
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(fetchMock).toHaveBeenCalledTimes(2);
      expect(screen.getByText("168")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("persists the provider cooldown across a page reload without another API request", async () => {
    vi.useFakeTimers();
    const rateLimitResponse = {
      ok: false,
      status: 503,
      headers: new Headers({ "Retry-After": "180" }),
      json: async () => ({
        error: {
          code: "upstream_unavailable",
          message: "Open-Meteo is temporarily rate-limiting environmental data requests.",
          details: { provider: "Open-Meteo Air Quality", rate_limited: true, retry_after_seconds: 180 },
        },
      }),
    };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(rateLimitResponse)
      .mockResolvedValueOnce({ ok: true, json: async () => buildSampleReport() });
    vi.stubGlobal("fetch", fetchMock);
    try {
      const firstPage = render(<App />);
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      firstPage.unmount();

      const reloadedPage = render(<App />);
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(180_000);
      });
      fireEvent.click(screen.getByRole("button", { name: "Retry" }));
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(fetchMock).toHaveBeenCalledTimes(2);
      expect(screen.getByText("168")).toBeInTheDocument();
      reloadedPage.unmount();
    } finally {
      vi.useRealTimers();
    }
  });

  it.each(["not-a-timestamp", "NaN", "Infinity", "99999999999999999"])(
    "clears malformed persisted cooldown value %s instead of locking retries",
    async (invalidDeadline) => {
      window.localStorage.setItem("airaware:open-meteo-cooldown-until:v1", invalidDeadline);
      const fetchMock = vi.fn().mockResolvedValue({
        ok: true,
        json: async () => buildSampleReport(),
      });
      vi.stubGlobal("fetch", fetchMock);

      render(<App />);

      expect(await screen.findByText("168")).toBeInTheDocument();
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(window.localStorage.getItem("airaware:open-meteo-cooldown-until:v1")).toBeNull();
    },
  );

  it("keeps cached report visible and suppresses long provider countdowns", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => buildSampleReport() })
      .mockResolvedValueOnce({
        ok: false,
        status: 503,
        headers: new Headers({ "Retry-After": "59964" }),
        json: async () => ({
          error: {
            code: "upstream_unavailable",
            message: "Open-Meteo is temporarily rate-limiting environmental data requests.",
            details: {
              provider: "Open-Meteo Weather",
              rate_limited: true,
              retry_after_seconds: 59964,
            },
          },
        }),
      });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    expect(await screen.findByText("168")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Refresh air quality data" }));

    expect(await screen.findByText("Provider Rate-Limited — Showing Stale Data")).toBeInTheDocument();
    expect(screen.getByText(/Cached data · Last updated/)).toBeInTheDocument();
    expect(screen.getByText("168")).toBeInTheDocument();
    expect(screen.queryByText(/59964|16 hours/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
  });

  it("recognizes stale-cache rate-limit metadata and waits before allowing refresh", async () => {
    vi.useFakeTimers();
    const staleReport = buildSampleReport({
      current_provenance: {
        ...buildSampleReport().current_provenance,
        is_cached: true,
        is_stale: true,
      },
      forecast_provenance: {
        ...buildSampleReport().forecast_provenance,
        is_cached: true,
        is_stale: true,
      },
      weather_provenance: {
        ...buildSampleReport().weather_provenance!,
        is_cached: true,
        is_stale: true,
      },
    });
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => buildSampleReport() })
      .mockResolvedValueOnce({
        ok: true,
        headers: new Headers({
          "Retry-After": "2",
          "X-Provider-Rate-Limited": "true",
        }),
        json: async () => staleReport,
      })
      .mockResolvedValueOnce({ ok: true, json: async () => buildSampleReport() });
    vi.stubGlobal("fetch", fetchMock);
    try {
      render(<App />);
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });
      fireEvent.click(screen.getByRole("button", { name: "Refresh air quality data" }));
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });

      expect(screen.getByText("Provider Rate-Limited — Showing Stale Data")).toBeInTheDocument();
      expect(screen.getByText(/Cached data · Last updated/)).toBeInTheDocument();
      expect(
        screen.getByText(
          `Cached data · Last updated ${new Date(staleReport.current_provenance.fetched_at ?? "").toLocaleString()}`
        )
      ).toBeInTheDocument();
      expect(screen.getByText(/Refresh failed; this report is stale/i)).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
      expect(screen.queryByText(/Retrieved live/)).not.toBeInTheDocument();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(2_000);
      });
      fireEvent.click(screen.getByRole("button", { name: "Refresh air quality data" }));
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(fetchMock).toHaveBeenCalledTimes(3);
    } finally {
      vi.useRealTimers();
    }
  });

  it("shows available weather with provenance when AQ data is rate-limited and unavailable", async () => {
    const partial = buildSampleReport({
      current_us_aqi: null,
      current_european_aqi: null,
      category: "Unavailable",
      severity: "unavailable",
      dominant_pollutant: null,
      pollutants: {
        pm2_5: null,
        pm10: null,
        nitrogen_dioxide: null,
        sulphur_dioxide: null,
        ozone: null,
        carbon_monoxide: null,
      },
      hourly_forecast: [],
      clean_air_windows: [],
      current_provenance: {
        ...buildSampleReport().current_provenance,
        fetched_at: null,
        is_available: false,
        rate_limited: true,
      },
      forecast_provenance: {
        ...buildSampleReport().forecast_provenance,
        fetched_at: null,
        is_available: false,
        rate_limited: true,
      },
      weather_provenance: {
        provider: "Open-Meteo Weather",
        data_kind: "modeled_estimate",
        observed_at: "2026-11-27T08:30",
        fetched_at: "2026-11-28T00:00:00Z",
        is_available: true,
        is_cached: true,
        is_stale: true,
        rate_limited: true,
        station_note: "Weather model estimate.",
      },
    });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      headers: new Headers({
        "Retry-After": "57676",
        "X-Provider-Rate-Limited": "true",
      }),
      json: async () => partial,
    }));

    render(<App />);

    expect(await screen.findByText("N/A")).toBeInTheDocument();
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("rate-limiting");
    expect(screen.getByText(/Stale cached weather · Last updated/)).toBeInTheDocument();
    expect(screen.getByText(/No successful air-quality retrieval is available/i)).toBeInTheDocument();
    expect(screen.queryByText(/57676|16 hours/i)).not.toBeInTheDocument();
  });

  it("keeps the previous report but labels it stale when refresh fails", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => buildSampleReport() })
      .mockResolvedValueOnce({
        ok: false,
        status: 503,
        json: async () => ({ error: { code: "upstream_unavailable", message: "Upstream timeout" } }),
      });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    expect(await screen.findByText("168")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Refresh air quality data" }));
    expect(await screen.findByText("Refresh Failed — Showing Stale Data")).toBeInTheDocument();
    expect(screen.getByText("168")).toBeInTheDocument();
    expect(screen.getByText(/Refresh failed; this report is stale/i)).toBeInTheDocument();
    expect(screen.getByText(/Stale cached weather · Last updated/)).toBeInTheDocument();
    expect(screen.queryByText(/Retrieved live/)).not.toBeInTheDocument();
  });

  it("restores a location-keyed last-known-good report after browser reload and labels it stale", async () => {
    const unavailable = {
      ok: false,
      status: 503,
      headers: new Headers({ "Retry-After": "59964" }),
      json: async () => ({
        error: {
          code: "upstream_unavailable",
          message: "Open-Meteo is temporarily rate-limiting environmental data requests.",
          details: { provider: "Open-Meteo Air Quality", rate_limited: true, retry_after_seconds: 59964 },
        },
      }),
    };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => buildSampleReport() })
      .mockResolvedValueOnce(unavailable);
    vi.stubGlobal("fetch", fetchMock);

    const firstPage = render(<App />);
    expect(await screen.findByText("168")).toBeInTheDocument();
    firstPage.unmount();

    const reloadedPage = render(<App />);
    expect(screen.getByText("168")).toBeInTheDocument();
    expect(await screen.findByText(/Provider Rate-Limited/)).toBeInTheDocument();
    expect(screen.getByText(/Refresh failed; this report is stale/i)).toBeInTheDocument();
    expect(screen.getByText(/Last successful retrieval:/)).toBeInTheDocument();
    expect(screen.queryByText(/Retrieved live/)).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    reloadedPage.unmount();
  });

  it("preserves prior AQ telemetry when a newer response contains weather only", async () => {
    const newerWeather = buildSampleReport({
      current_us_aqi: null,
      current_european_aqi: null,
      category: "Unavailable",
      severity: "unavailable",
      dominant_pollutant: null,
      pollutants: {
        pm2_5: null,
        pm10: null,
        nitrogen_dioxide: null,
        sulphur_dioxide: null,
        ozone: null,
        carbon_monoxide: null,
      },
      current_provenance: {
        ...buildSampleReport().current_provenance,
        fetched_at: null,
        is_available: false,
        rate_limited: true,
      },
      forecast_provenance: {
        ...buildSampleReport().forecast_provenance,
        fetched_at: null,
        is_available: false,
        rate_limited: true,
      },
      hourly_forecast: [],
      clean_air_windows: [],
      weather: { ...buildSampleReport().weather, temperature_c: 27.1 },
      weather_provenance: {
        ...buildSampleReport().weather_provenance!,
        fetched_at: "2026-11-28T00:00:00Z",
        is_available: true,
        is_cached: false,
        is_stale: false,
        rate_limited: false,
      },
    });
    vi.stubGlobal("fetch", vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => buildSampleReport() })
      .mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ "X-Provider-Rate-Limited": "true", "Retry-After": "59964" }),
        json: async () => newerWeather,
      }));

    render(<App />);
    expect(await screen.findByText("168")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Refresh air quality data" }));

    expect(await screen.findByText(/Provider Rate-Limited/)).toBeInTheDocument();
    expect(screen.getByText("168")).toBeInTheDocument();
    expect(screen.getAllByText(/Stale/).length).toBeGreaterThan(0);
    expect(screen.getByText(/27\.1/)).toBeInTheDocument();
    expect(screen.getByText(/Live weather · Last updated/)).toBeInTheDocument();
  });

  it("does not replace a newer source snapshot with an older successful response", async () => {
    const newer = buildSampleReport();
    const older = buildSampleReport({
      current_us_aqi: 52,
      current_provenance: {
        ...buildSampleReport().current_provenance,
        fetched_at: "2026-11-27T02:00:00Z",
      },
      forecast_provenance: {
        ...buildSampleReport().forecast_provenance,
        fetched_at: "2026-11-27T02:00:00Z",
      },
      weather_provenance: {
        ...buildSampleReport().weather_provenance!,
        fetched_at: "2026-11-27T02:00:00Z",
      },
    });
    vi.stubGlobal("fetch", vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => newer })
      .mockResolvedValueOnce({ ok: true, json: async () => older }));

    render(<App />);
    expect(await screen.findByText("168")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Refresh air quality data" }));

    expect(await screen.findByText(/Open-Meteo is temporarily unavailable/)).toBeInTheDocument();
    expect(screen.getByText("168")).toBeInTheDocument();
    expect(screen.queryByText("52")).not.toBeInTheDocument();
    expect(screen.getByText(/Last successful retrieval:/)).toBeInTheDocument();
    const snapshotKey = Object.keys(window.localStorage).find((key) => key.startsWith("airaware:telemetry:last-good:v1:"));
    const snapshot = JSON.parse(window.localStorage.getItem(snapshotKey!) ?? "null");
    expect(snapshot.report.current_provenance.fetched_at).toBe("2026-11-28T00:00:00Z");
  });

  it("normalizes browser snapshot keys to backend coordinate precision and timezone", () => {
    const location = {
      name: "Rajkot",
      latitude: 22.36661,
      longitude: 70.79541,
      timezone: "Asia/Kolkata",
    };
    expect(telemetrySnapshotKey(location)).toBe("22.3666:70.7954:Asia/Kolkata");
    expect(telemetrySnapshotKey({ ...location, timezone: "UTC" })).not.toBe(telemetrySnapshotKey(location));
    expect(telemetrySnapshotKey({ ...location, latitude: 22.3671 })).not.toBe(telemetrySnapshotKey(location));
  });

  it("expires old source readings while preserving their original timestamps", () => {
    const location = buildSampleReport().location;
    saveTelemetrySnapshot(location, buildSampleReport());
    const loaded = loadTelemetrySnapshot(location, Date.parse("2026-11-29T00:00:00.001Z"));

    expect(loaded.expired).toBe(true);
    expect(loaded.report?.current_us_aqi).toBeNull();
    expect(loaded.report?.pollutants.pm2_5).toBeNull();
    expect(loaded.report?.weather.temperature_c).toBeNull();
    expect(loaded.report?.hourly_forecast[0].us_aqi).toBeNull();
    expect(loaded.report?.current_provenance.is_available).toBe(false);
    expect(loaded.report?.current_provenance.is_expired).toBe(true);
    expect(loaded.report?.current_provenance.fetched_at).toBe("2026-11-28T00:00:00Z");
  });

  it("does not replace an expired newer snapshot with an older successful response", () => {
    const location = buildSampleReport().location;
    saveTelemetrySnapshot(location, buildSampleReport());
    const newerExpired = loadTelemetrySnapshot(location, Date.parse("2026-11-29T00:00:00.001Z")).report;
    const older = buildSampleReport({
      current_provenance: {
        ...buildSampleReport().current_provenance,
        fetched_at: "2026-11-27T02:00:00Z",
      },
      forecast_provenance: {
        ...buildSampleReport().forecast_provenance,
        fetched_at: "2026-11-27T02:00:00Z",
      },
      weather_provenance: {
        ...buildSampleReport().weather_provenance!,
        fetched_at: "2026-11-27T02:00:00Z",
      },
    });

    const merged = mergeTelemetryReports(newerExpired, older);

    expect(merged.current_us_aqi).toBeNull();
    expect(merged.current_provenance.is_expired).toBe(true);
    expect(merged.current_provenance.fetched_at).toBe("2026-11-28T00:00:00Z");
  });

  it("shows an explicit expired state instead of rendering expired telemetry values", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-29T00:00:00.001Z"));
    const location = buildSampleReport().location;
    window.localStorage.setItem("airaware:last-location:v1", JSON.stringify(location));
    saveTelemetrySnapshot(location, buildSampleReport());
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
    const view = render(<App />);
    try {
      await act(async () => { await Promise.resolve(); });
      expect(screen.getByText("Saved Data Expired")).toBeInTheDocument();
      expect(screen.getByText("N/A")).toBeInTheDocument();
      expect(screen.queryByText("168")).not.toBeInTheDocument();
      expect(screen.getByText(/Expired cached data · Last updated/)).toBeInTheDocument();
    } finally {
      view.unmount();
      vi.useRealTimers();
    }
  });

  it("expires displayed data after its age limit while the tab remains open", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-28T23:00:00Z"));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      json: async () => buildSampleReport(),
    }));
    const view = render(<App />);
    try {
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(screen.getByText("168")).toBeInTheDocument();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(60 * 60 * 1000 + 2);
      });
      expect(screen.getByText("Saved Data Expired")).toBeInTheDocument();
      expect(screen.getByText("N/A")).toBeInTheDocument();
      expect(screen.queryByText("168")).not.toBeInTheDocument();
    } finally {
      view.unmount();
      vi.useRealTimers();
    }
  });

  it("removes corrupted telemetry snapshots from localStorage", () => {
    const location = buildSampleReport().location;
    const storageKey = telemetrySnapshotStorageKey(location);
    window.localStorage.setItem(storageKey, "{not-json");

    expect(loadTelemetrySnapshot(location).report).toBeNull();
    expect(window.localStorage.getItem(storageKey)).toBeNull();
  });

  it("rejects a stored report whose location does not match its cache key", () => {
    const location = buildSampleReport().location;
    const report = buildSampleReport({
      location: { ...location, name: "Mumbai", latitude: 19.076, longitude: 72.8777 },
    });
    const restored = restoreTelemetrySnapshot(location, {
      key: telemetrySnapshotKey(location),
      report,
    });

    expect(restored).toBeNull();
  });

  it("rejects malformed telemetry instead of accepting it as a successful refresh", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ current_us_aqi: 500, location: { name: "Another City" } }),
    }));
    await expect(fetchAirQuality({
      name: "New Delhi", latitude: 28.6139, longitude: 77.209, timezone: "Asia/Kolkata",
    })).rejects.toMatchObject({ code: "invalid_response" });
  });

  it("rejects an otherwise valid telemetry response for a different selected city", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => buildSampleReport({
        location: {
          name: "Mumbai", latitude: 19.076, longitude: 72.8777,
          country: "India", admin1: "Maharashtra", timezone: "Asia/Kolkata",
        },
      }),
    }));
    await expect(fetchAirQuality({
      name: "New Delhi", latitude: 28.6139, longitude: 77.209, timezone: "Asia/Kolkata",
    })).rejects.toMatchObject({ code: "invalid_response" });
  });

  it("clearly labels backend stale-cache responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => buildSampleReport({
          current_provenance: {
            ...buildSampleReport().current_provenance,
            is_cached: true,
            is_stale: true,
          },
          forecast_provenance: {
            ...buildSampleReport().forecast_provenance,
            is_cached: true,
            is_stale: true,
          },
          weather_provenance: {
            ...buildSampleReport().weather_provenance!,
            is_cached: true,
            is_stale: true,
          },
        }),
      })
    );

    render(<App />);

    expect(await screen.findByText(/Showing Stale Data/)).toBeInTheDocument();
    expect(screen.getByText(/last successful retrieval/i)).toBeInTheDocument();
    expect(screen.getByText(/Stale cached forecast/)).toBeInTheDocument();
    expect(screen.queryByText(/Retrieved live/)).not.toBeInTheDocument();
  });

  it("collapses repeated refresh clicks while a request is in flight", async () => {
    let resolveRefresh: ((response: Response) => void) | undefined;
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => buildSampleReport() })
      .mockImplementationOnce(() => new Promise<Response>((resolve) => {
        resolveRefresh = resolve;
      }));
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    expect(await screen.findByText("168")).toBeInTheDocument();

    const refresh = screen.getByRole("button", { name: "Refresh air quality data" });
    fireEvent.click(refresh);
    fireEvent.click(refresh);
    fireEvent.click(refresh);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(fetchMock).toHaveBeenCalledTimes(2);

    resolveRefresh?.({ ok: true, json: async () => buildSampleReport() } as Response);
  });

  it("searches cities and fetches selected city AQI", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/locations/search")) {
        return {
          ok: true,
          json: async () => ({
            query: "Rajkot",
            provider: "Open-Meteo Geocoding",
            results: [
              {
                name: "Rajkot",
                latitude: 22.2916,
                longitude: 70.7932,
                country: "India",
                admin1: "Gujarat",
                timezone: "Asia/Kolkata",
              },
            ],
          }),
        } as Response;
      }
      if (url.includes("lat=22.2916")) {
        return {
          ok: true,
          json: async () =>
            buildSampleReport({
              location: {
                name: "Rajkot",
                latitude: 22.2916,
                longitude: 70.7932,
                country: "India",
                admin1: "Gujarat",
                timezone: "Asia/Kolkata",
              },
              current_us_aqi: 83,
              category: "Moderate",
              severity: "moderate",
            }),
        } as Response;
      }
      return {
        ok: true,
        json: async () => buildSampleReport(),
      } as Response;
    });

    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    expect(await screen.findByText("168")).toBeInTheDocument();

    const searchInputs = screen.getAllByLabelText("Search city for air quality");
    fireEvent.focus(searchInputs[0]);
    fireEvent.change(searchInputs[0], { target: { value: "Rajkot" } });

    const rajkotOption = await screen.findByText("Rajkot");
    fireEvent.click(rajkotOption);

    await waitFor(() => {
      expect(screen.getByText("83")).toBeInTheDocument();
    });
  });

  it("persists household profile edits to localStorage", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => buildSampleReport(),
      })
    );

    render(<App />);
    expect(await screen.findByText("168")).toBeInTheDocument();

    const householdButtons = screen.getAllByRole("button", { name: /Household/i });
    fireEvent.click(householdButtons[0]);

    const childrenBtn = await screen.findByText("Children");
    fireEvent.click(childrenBtn);

    const saved = window.localStorage.getItem("airaware:household-profile:v1");
    expect(saved).toContain("children");
  });

  it("provides compact navigation and a separate search row below wide desktop", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      json: async () => buildSampleReport(),
    }));
    render(<App />);
    expect(await screen.findByText("168")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Toggle navigation menu" }));
    const compactNav = screen.getByRole("navigation", { name: "Compact primary sections" });
    expect(compactNav).toHaveTextContent("Overview");
    expect(compactNav).toHaveTextContent("Field Guides");
    expect(screen.getAllByLabelText("Search city for air quality").length).toBeGreaterThan(0);
  });
});
