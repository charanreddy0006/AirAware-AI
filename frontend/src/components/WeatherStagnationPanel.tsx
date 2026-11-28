import { Compass, Droplets, Layers, Thermometer, Wind } from "lucide-react";
import type { AtmosphericStagnationRisk, DataProvenance, WeatherSnapshot } from "../types/airQuality";
import { getStagnationBadgeStyle } from "../utils/aqi";

interface WeatherStagnationPanelProps {
  weather: WeatherSnapshot;
  stagnationRisk: AtmosphericStagnationRisk;
  provenance?: DataProvenance | null;
  refreshFailed?: boolean;
}

function formatMetric(value: number | null, unit: string, decimals = 1): string {
  if (value === null) return "Unavailable";
  return `${value.toFixed(decimals)} ${unit}`;
}

export function WeatherStagnationPanel({
  weather,
  stagnationRisk,
  provenance,
  refreshFailed = false,
}: WeatherStagnationPanelProps) {
  const badgeStyle = getStagnationBadgeStyle(stagnationRisk.risk_level);

  return (
    <section
      id="meteorology"
      aria-label="Weather and Winter Stagnation"
      className="space-y-4"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-[#315B46]">The conditions</p>
          <h2 className="mt-1 font-editorial text-3xl font-normal tracking-tight text-[#292D29]">
            Weather &amp; dispersion
          </h2>
        </div>
        <span
          className={`inline-flex items-center rounded border px-2.5 py-0.5 text-xs font-medium capitalize ${badgeStyle}`}
        >
          Stagnation risk: {stagnationRisk.risk_level}
        </span>
      </div>

      {provenance && (
        <p className="text-[11px] text-[#777A70]" aria-label="Weather data provenance">
          {provenance.is_available === false
            ? provenance.is_expired
              ? `Cached weather expired · Last updated ${provenance.fetched_at ? new Date(provenance.fetched_at).toLocaleString() : "Unavailable"}`
              : "Weather data unavailable"
            : `${provenance.is_stale ? "Stale cached weather" : refreshFailed ? "Last successful weather · Refresh failed" : provenance.is_cached ? "Cached weather" : "Live weather"}${provenance.fetched_at ? ` · Last updated ${new Date(provenance.fetched_at).toLocaleString()}` : ""}`}
        </p>
      )}

      <div className="border-y border-[#E8E6DF]">
        <div className="grid grid-cols-2 divide-y divide-[#E8E6DF] lg:grid-cols-4 lg:divide-x lg:divide-y-0">
          <div className="p-4">
            <div className="flex items-center gap-1.5 text-xs text-[#777A70] mb-1.5">
              <Thermometer className="w-3.5 h-3.5 text-[#315B46]" />
              <span>Temperature</span>
            </div>
            <p className="text-xl font-semibold text-[#292D29] tabular-nums">
              {formatMetric(weather.temperature_c, "°C")}
            </p>
          </div>

          <div className="p-4 border-l border-[#E2E1D9] lg:border-l-0">
            <div className="flex items-center gap-1.5 text-xs text-[#777A70] mb-1.5">
              <Droplets className="w-3.5 h-3.5 text-[#315B46]" />
              <span>Relative Humidity</span>
            </div>
            <p className="text-xl font-semibold text-[#292D29] tabular-nums">
              {formatMetric(weather.relative_humidity_pct, "%", 0)}
            </p>
          </div>

          <div className="p-4">
            <div className="flex items-center gap-1.5 text-xs text-[#777A70] mb-1.5">
              <Wind className="w-3.5 h-3.5 text-[#315B46]" />
              <span>Wind Speed</span>
            </div>
            <div className="flex items-baseline gap-2">
              <p className="text-xl font-semibold text-[#292D29] tabular-nums">
                {formatMetric(weather.wind_speed_kmh, "km/h")}
              </p>
              {weather.wind_direction_deg !== null && (
                <span className="text-xs text-[#777A70] inline-flex items-center gap-0.5 tabular-nums">
                  <Compass className="w-3 h-3" />
                  {weather.wind_direction_deg.toFixed(0)}°
                </span>
              )}
            </div>
          </div>

          <div className="p-4 border-l border-[#E2E1D9] lg:border-l-0">
            <div className="flex items-center gap-1.5 text-xs text-[#777A70] mb-1.5">
              <Layers className="w-3.5 h-3.5 text-[#315B46]" />
              <span>Boundary Layer Height</span>
            </div>
            <p className="text-xl font-semibold text-[#292D29] tabular-nums">
              {formatMetric(weather.boundary_layer_height_m, "m", 0)}
            </p>
          </div>
        </div>

        <div className="space-y-2 border-t border-[#E8E6DF] bg-[#E8E6DF]/45 px-4 py-4 sm:px-5">
          <p className="text-sm font-medium text-[#292D29]">{stagnationRisk.summary}</p>
          {stagnationRisk.factors.length > 0 && (
            <ul className="space-y-1 text-xs text-[#777A70] list-disc list-inside">
              {stagnationRisk.factors.map((factor) => (
                <li key={factor}>{factor}</li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}
