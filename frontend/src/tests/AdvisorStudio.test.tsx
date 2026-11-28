import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AdvisorStudio } from "../components/AdvisorStudio";
import type { AirQualityReport, HouseholdProfile, LocationResult } from "../types/airQuality";

const location: LocationResult = {
  name: "Rajkot", latitude: 22.3, longitude: 70.8, country: "India", timezone: "Asia/Kolkata",
};
const profile: HouseholdProfile = {
  sensitivities: ["children"], has_hepa_purifier: false, window_sealing: "average",
  cooking_fuel: "unknown", has_kitchen_exhaust_hood: false, commute_mode: "mixed", notes: "",
};
const report = {
  current_us_aqi: 83, category: "Moderate",
  current_provenance: { provider: "Open-Meteo", is_cached: false },
  hourly_forecast: [{}, {}],
} as unknown as AirQualityReport;

function responseFor(url: string) {
  const source = {
    provider: "Open-Meteo Air Quality", data_kind: "modeled_estimate", observed_at: "2026-11-27T08:00",
    fetched_at: "2026-11-27T03:00:00Z", is_available: true, is_cached: true, is_stale: true,
    station_note: "Stale modeled outdoor telemetry.",
  };
  const base = {
    grounded_metrics_used: ["Current US AQI: 83 (Moderate)"], disclaimer: "Educational guidance.",
    model_used: "gemini-test", is_cached: false,
    telemetry_provenance: {
      current: source,
      forecast: { ...source, data_kind: "forecast" },
      weather: { ...source, provider: "Open-Meteo Weather", is_available: false, fetched_at: null },
    },
  };
  if (url.endsWith("/routine")) return {
    ...base, headline: "A considered family day", schedule_date: "2026-11-27", schedule_day: "today", best_outdoor_window_summary: "Compare forecast periods.",
    schedule: ["Morning", "Afternoon", "Evening"].map((daypart) => ({ daypart, time_window: "08:00-09:00", activity: `${daypart} activities`, emission_saving_tip: "Walk the shorter route.", exposure_precaution: "Use the forecast as a guide.", priority: "medium" })),
    commute_and_energy_tips: ["Avoid unnecessary idling."],
  };
  if (url.endsWith("/indoor")) return {
    ...base, ventilation_decision: "seal_and_filter", ventilation_summary: "Use outdoor conditions to time ventilation.",
    actions: [{ title: "Run filtration", rationale: "Use the purifier if available.", cost_tier: "equipment", priority: "today" }],
    avoid_indoors: ["Avoid indoor smoke."],
  };
  if (url.endsWith("/explain")) return {
    ...base, overall_summary: "A plain-language overview.", winter_smog_mechanics: "Weather affects dispersion.",
    pollutant_breakdowns: [{ pollutant: "PM2.5", observed_value: "24.7 µg/m³", likely_winter_sources: "Combustion", family_impact_summary: "Fine particles can enter the lungs." }],
    sensitive_group_guidance: ["Consider household sensitivities."],
  };
  return { ...base, answer: "The current modeled AQI is 83.", key_takeaways: ["This is an outdoor model estimate."] };
}

describe("AdvisorStudio", () => {
  it("connects the planner, indoor guide, explainer and grounded chat to their API routes", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => ({
      ok: true,
      json: async () => responseFor(String(input)),
    } as Response));
    vi.stubGlobal("fetch", fetchMock);
    render(<AdvisorStudio location={location} profile={profile} report={report} />);

    fireEvent.click(screen.getByRole("button", { name: /Build today's plan/i }));
    expect(await screen.findByText("A considered family day")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Indoor air advisor/i }));
    fireEvent.click(screen.getByRole("button", { name: /Review home guidance/i }));
    expect(await screen.findByText("Use outdoor conditions to time ventilation.")).toBeInTheDocument();
    expect(screen.getByText(/AQ: stale cached/)).toBeInTheDocument();
    expect(screen.getByText(/weather: unavailable/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Pollution explainer/i }));
    fireEvent.click(screen.getByRole("button", { name: /Explain today's mix/i }));
    expect(await screen.findByText("A plain-language overview.")).toBeInTheDocument();
    expect(screen.getByText("24.7 µg/m³")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Air quality assistant/i }));
    fireEvent.click(screen.getByRole("button", { name: /air quality of Rajkot/i }));
    expect(await screen.findByText("The current modeled AQI is 83.")).toBeInTheDocument();

    expect(fetchMock.mock.calls.map(([input]) => String(input))).toEqual([
      "/api/advisor/routine", "/api/advisor/indoor", "/api/advisor/explain", "/api/advisor/chat",
    ]);
  });

  it("shows a user-friendly grounding error and allows retry", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      status: 502,
      json: async () => ({ error: { code: "ai_ungrounded_measurement", message: "The model measurement was not present in telemetry." } }),
    }));
    render(<AdvisorStudio location={location} profile={profile} report={report} />);
    fireEvent.click(screen.getByRole("button", { name: /Air quality assistant/i }));
    fireEvent.change(screen.getByLabelText("Your air quality question"), { target: { value: "Can you tell me the air quality of Rajkot?" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText(/could not be verified against the available telemetry/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("explains missing Gemini configuration without blocking the dashboard", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      status: 503,
      json: async () => ({ error: { code: "ai_not_configured", message: "AI advice is unavailable because GEMINI_API_KEY is not configured in backend/.env." } }),
    }));
    render(<AdvisorStudio location={location} profile={profile} report={report} />);
    fireEvent.click(screen.getByRole("button", { name: /Build today's plan/i }));
    expect(await screen.findByText("AI features need server configuration")).toBeInTheDocument();
    expect(screen.getByText(/The air-quality dashboard remains available without it/)).toBeInTheDocument();
  });
});
