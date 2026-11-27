import { describe, expect, it } from "vitest";
import { formatForecastDate, formatHourLabel, getDeterministicGuidance } from "../utils/aqi";
import type { HouseholdProfile } from "../types/airQuality";

const baseProfile: HouseholdProfile = {
  sensitivities: [],
  has_hepa_purifier: false,
  window_sealing: "average",
  cooking_fuel: "unknown",
  has_kitchen_exhaust_hood: false,
  commute_mode: "mixed",
  notes: "",
};

describe("AQI guidance and forecast labels", () => {
  it("tailors moderate category advice when the household has a sensitive group", () => {
    const general = getDeterministicGuidance("Moderate", baseProfile);
    const sensitive = getDeterministicGuidance("Moderate", {
      ...baseProfile,
      sensitivities: ["asthma_respiratory"],
    });
    expect(general).toContain("sensitive individuals");
    expect(sensitive).toContain("sensitive household members");
    expect(sensitive).not.toBe(general);
  });

  it("formats forecast wall-clock timestamps without applying the browser timezone", () => {
    expect(formatHourLabel("2026-11-27T13:05")).toMatch(/Nov 27.*13:05/);
    expect(formatForecastDate("2026-11-27T13:05")).toBe("Nov 27");
  });
});
