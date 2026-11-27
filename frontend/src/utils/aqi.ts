import type {
  AQICategory,
  HouseholdProfile,
  StagnationRiskLevel,
} from "../types/airQuality";

export interface AqiEditorialTheme {
  textColor: string;
  accentBar: string;
  pillBg: string;
  pillBorder: string;
}

const DEFAULT_THEME: AqiEditorialTheme = {
  textColor: "text-[#777A70]",
  accentBar: "bg-[#777A70]",
  pillBg: "bg-[#ECEDE6]",
  pillBorder: "border-[#E2E1D9]",
};

const AQI_THEMES: Record<AQICategory, AqiEditorialTheme> = {
  Good: {
    textColor: "text-[#315B46]",
    accentBar: "bg-[#315B46]",
    pillBg: "bg-[#DCE5DA]",
    pillBorder: "border-[#C4D3C1]",
  },
  Moderate: {
    textColor: "text-[#586336]",
    accentBar: "bg-[#6C7744]",
    pillBg: "bg-[#ECEEE2]",
    pillBorder: "border-[#D8DBC8]",
  },
  "Unhealthy for Sensitive Groups": {
    textColor: "text-[#8A5A19]",
    accentBar: "bg-[#A87022]",
    pillBg: "bg-[#F3ECE0]",
    pillBorder: "border-[#E3D5BE]",
  },
  Unhealthy: {
    textColor: "text-[#9A3B26]",
    accentBar: "bg-[#B2472F]",
    pillBg: "bg-[#F4E7E3]",
    pillBorder: "border-[#E3C9C2]",
  },
  "Very Unhealthy": {
    textColor: "text-[#7E2822]",
    accentBar: "bg-[#8F3029]",
    pillBg: "bg-[#EFE0DE]",
    pillBorder: "border-[#DCBDB9]",
  },
  Hazardous: {
    textColor: "text-[#5E1D19]",
    accentBar: "bg-[#6E221D]",
    pillBg: "bg-[#EAD8D6]",
    pillBorder: "border-[#D4B3AF]",
  },
  Unavailable: DEFAULT_THEME,
};

export function getAqiTheme(category: AQICategory): AqiEditorialTheme {
  return AQI_THEMES[category] ?? DEFAULT_THEME;
}

export function getStagnationBadgeStyle(risk: StagnationRiskLevel): string {
  switch (risk) {
    case "high":
      return "bg-[#F4E7E3] text-[#9A3B26] border-[#E3C9C2]";
    case "moderate":
      return "bg-[#F3ECE0] text-[#8A5A19] border-[#E3D5BE]";
    case "low":
      return "bg-[#DCE5DA] text-[#315B46] border-[#C4D3C1]";
    default:
      return "bg-[#ECEDE6] text-[#777A70] border-[#E2E1D9]";
  }
}

export function getDeterministicGuidance(
  category: AQICategory,
  profile: HouseholdProfile
): string {
  const sensitivityLabels: Partial<Record<HouseholdProfile["sensitivities"][number], string>> = {
    children: "children",
    older_adults: "older adults",
    asthma_respiratory: "people with asthma or respiratory sensitivities",
    cardiovascular: "people with cardiovascular conditions",
    pregnant: "pregnant household members",
    outdoor_commuter: "people who commute outdoors",
  };
  const selectedGroups = profile.sensitivities.map((group) => sensitivityLabels[group]);
  const hasSensitive = selectedGroups.length > 0;

  switch (category) {
    case "Good":
      return "Air quality is satisfactory. Normal outdoor activities and natural cross-ventilation are generally appropriate.";
    case "Moderate":
      return hasSensitive
        ? "Acceptable for most, but sensitive household members should monitor symptoms and avoid prolonged heavy exertion near busy roads."
        : "Acceptable air quality for most people; sensitive individuals may experience mild irritation during prolonged outdoor exertion.";
    case "Unhealthy for Sensitive Groups":
      return hasSensitive
        ? `Elevated smog alert for your household profile (${selectedGroups.join(", ")}): reduce prolonged or heavy outdoor exertion and use lower-pollution forecast windows when practical.`
        : "Sensitive groups should reduce prolonged or heavy outdoor exertion; general public can keep outdoor time moderate.";
    case "Unhealthy":
      return "Everyone may begin to experience health effects. Move exercise indoors, keep windows closed during peak stagnation, and run filtration if available.";
    case "Very Unhealthy":
      return "Health alert: avoid prolonged outdoor exertion. Keep windows sealed, avoid indoor smoke sources, and use a well-fitted N95/KN95 mask if commuting.";
    case "Hazardous":
      return "Emergency air-quality conditions. Stay indoors with windows sealed, run HEPA filtration continuously, and minimize all non-essential travel.";
    default:
      return "Live AQI classification is currently unavailable from the upstream model. Rely on local official advisories if visibility or haze is severe.";
  }
}

function forecastLocalDate(isoTime: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(isoTime);
  if (!match) return null;
  const [, year, month, day, hour, minute] = match;
  return new Date(Date.UTC(Number(year), Number(month) - 1, Number(day), Number(hour), Number(minute)));
}

export function formatHourLabel(isoTime: string): string {
  const date = forecastLocalDate(isoTime);
  if (!date) return isoTime;
  return new Intl.DateTimeFormat("en", {
    month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: "UTC",
  }).format(date);
}

export function formatTimeOnly(isoTime: string): string {
  const date = forecastLocalDate(isoTime);
  if (!date) return isoTime;
  return new Intl.DateTimeFormat("en", {
    hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: "UTC",
  }).format(date);
}

export function formatForecastDate(isoTime: string): string {
  const date = forecastLocalDate(isoTime);
  if (!date) return isoTime;
  return new Intl.DateTimeFormat("en", {
    month: "short", day: "2-digit", timeZone: "UTC",
  }).format(date);
}
