import type { DataProvenance, HouseholdProfile, LocationResult } from "./airQuality";

export interface AdvisorTelemetryProvenance {
  current: DataProvenance;
  forecast: DataProvenance;
  weather: DataProvenance | null;
}

export interface AdvisorRequest {
  latitude: number;
  longitude: number;
  location_name: string;
  timezone: string;
  profile: HouseholdProfile;
}

export interface AdvisorResponseBase {
  grounded_metrics_used: string[];
  disclaimer: string;
  model_used: string;
  is_cached: boolean;
  telemetry_provenance?: AdvisorTelemetryProvenance | null;
}

export interface RoutineResponse extends AdvisorResponseBase {
  headline: string;
  schedule_date: string;
  schedule_day: "today" | "tomorrow";
  best_outdoor_window_summary: string;
  schedule: {
    daypart: "Morning" | "Afternoon" | "Evening";
    time_window: string;
    activity: string;
    emission_saving_tip: string;
    exposure_precaution: string;
    priority: "high" | "medium" | "low";
  }[];
  commute_and_energy_tips: string[];
}

export interface IndoorResponse extends AdvisorResponseBase {
  ventilation_decision: "seal_and_filter" | "brief_cross_ventilation" | "relative_lower_pollution_window" | "data_unavailable";
  ventilation_summary: string;
  actions: {
    title: string;
    rationale: string;
    cost_tier: "zero_cost" | "low_cost" | "equipment";
    priority: "immediate" | "today" | "ongoing";
  }[];
  avoid_indoors: string[];
}

export interface ExplanationResponse extends AdvisorResponseBase {
  overall_summary: string;
  winter_smog_mechanics: string;
  pollutant_breakdowns: {
    pollutant: string;
    observed_value: string;
    likely_winter_sources: string;
    family_impact_summary: string;
  }[];
  sensitive_group_guidance: string[];
}

export interface ChatResponse extends AdvisorResponseBase {
  answer: string;
  key_takeaways: string[];
}

export type ChatTurn = { role: "user" | "assistant"; content: string };

export function advisorRequest(
  location: LocationResult,
  profile: HouseholdProfile
): AdvisorRequest {
  return {
    latitude: location.latitude,
    longitude: location.longitude,
    location_name: location.name,
    timezone: location.timezone || "auto",
    profile,
  };
}
