export type DataKind = "modeled_estimate" | "forecast" | "station_observation";

export interface DataProvenance {
  provider: string;
  data_kind: DataKind;
  observed_at: string | null;
  fetched_at: string | null;
  is_available?: boolean;
  is_cached: boolean;
  is_stale?: boolean;
  is_expired?: boolean;
  rate_limited?: boolean;
  station_note: string;
}

export type AQICategory =
  | "Good"
  | "Moderate"
  | "Unhealthy for Sensitive Groups"
  | "Unhealthy"
  | "Very Unhealthy"
  | "Hazardous"
  | "Unavailable";

export type PollutionSeverity =
  | "minimal"
  | "moderate"
  | "elevated"
  | "high"
  | "very_high"
  | "severe"
  | "unavailable";

export type StagnationRiskLevel = "low" | "moderate" | "high" | "unavailable";

export interface LocationResult {
  name: string;
  latitude: number;
  longitude: number;
  country?: string | null;
  admin1?: string | null;
  timezone: string;
}

export interface LocationSearchResponse {
  query: string;
  results: LocationResult[];
  provider: string;
}

export interface PollutantReadings {
  pm2_5: number | null;
  pm10: number | null;
  nitrogen_dioxide: number | null;
  sulphur_dioxide: number | null;
  ozone: number | null;
  carbon_monoxide: number | null;
}

export interface WeatherSnapshot {
  temperature_c: number | null;
  relative_humidity_pct: number | null;
  wind_speed_kmh: number | null;
  wind_direction_deg: number | null;
  surface_pressure_hpa: number | null;
  boundary_layer_height_m: number | null;
  precipitation_mm: number | null;
}

export interface AtmosphericStagnationRisk {
  risk_level: StagnationRiskLevel;
  summary: string;
  factors: string[];
}

export interface CleanAirWindow {
  start_time: string;
  end_time: string;
  average_us_aqi: number | null;
  max_us_aqi: number | null;
  category: AQICategory;
  note: string;
}

export interface HourlyForecastPoint {
  time: string;
  us_aqi: number | null;
  european_aqi: number | null;
  category: AQICategory;
  pm2_5: number | null;
  pm10: number | null;
  nitrogen_dioxide: number | null;
  ozone: number | null;
  temperature_c: number | null;
  wind_speed_kmh: number | null;
  boundary_layer_height_m: number | null;
}

export interface AirQualityReport {
  location: LocationResult;
  current_us_aqi: number | null;
  current_european_aqi: number | null;
  category: AQICategory;
  severity: PollutionSeverity;
  dominant_pollutant: string | null;
  pollutants: PollutantReadings;
  weather: WeatherSnapshot;
  stagnation_risk: AtmosphericStagnationRisk;
  clean_air_windows: CleanAirWindow[];
  hourly_forecast: HourlyForecastPoint[];
  current_provenance: DataProvenance;
  forecast_provenance: DataProvenance;
  weather_provenance?: DataProvenance | null;
  health_disclaimer: string;
}

export type SensitivityGroup =
  | "children"
  | "older_adults"
  | "asthma_respiratory"
  | "cardiovascular"
  | "pregnant"
  | "outdoor_commuter";

export type CookingFuel =
  | "electric_induction"
  | "natural_gas"
  | "lpg"
  | "solid_fuel_wood_coal"
  | "unknown";

export type CommuteMode =
  | "walk_bike"
  | "public_transit"
  | "car"
  | "work_from_home"
  | "mixed";

export interface HouseholdProfile {
  sensitivities: SensitivityGroup[];
  has_hepa_purifier: boolean;
  window_sealing: "well_sealed" | "average" | "drafty";
  cooking_fuel: CookingFuel;
  has_kitchen_exhaust_hood: boolean;
  commute_mode: CommuteMode;
  notes: string;
}
