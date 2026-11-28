import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import type { AirQualityReport } from "../types/airQuality";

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
      fetched_at: "2026-11-27T03:00:00Z",
      is_cached: false,
      station_note: "Gridded atmospheric model estimates.",
    },
    forecast_provenance: {
      provider: "Open-Meteo Air Quality & Weather",
      data_kind: "forecast",
      observed_at: "2026-11-27T08:00",
      fetched_at: "2026-11-27T03:00:00Z",
      is_cached: false,
      station_note: "48-hour model forecast.",
    },
    weather_provenance: {
      provider: "Open-Meteo Weather",
      data_kind: "modeled_estimate",
      observed_at: "2026-11-27T08:30",
      fetched_at: "2026-11-27T03:00:00Z",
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
        fetched_at: "2026-11-27T03:00:00Z",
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
    expect(screen.getByText(/Last successful weather · Refresh failed/)).toBeInTheDocument();
    expect(screen.queryByText(/Retrieved live/)).not.toBeInTheDocument();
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
