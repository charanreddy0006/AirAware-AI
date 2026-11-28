import { useState } from "react";
import { Clock } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type {
  CleanAirWindow,
  DataProvenance,
  HourlyForecastPoint,
} from "../types/airQuality";
import { formatForecastDate, formatHourLabel, formatTimeOnly } from "../utils/aqi";

interface ForecastSectionProps {
  forecast: HourlyForecastPoint[];
  cleanWindows: CleanAirWindow[];
  provenance: DataProvenance;
  timezone: string;
}

type MetricView = "us_aqi" | "pm2_5";

export function ForecastSection({
  forecast,
  cleanWindows,
  provenance,
  timezone,
}: ForecastSectionProps) {
  const [metric, setMetric] = useState<MetricView>("us_aqi");

  const chartData = forecast.map((point) => ({
    ...point,
    label: formatHourLabel(point.time),
  }));

  return (
    <section
      id="forecast"
      aria-label="48-Hour Forecast and Clean Air Windows"
      className="space-y-4"
    >
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-[#315B46]">What may come next</p>
              <h2 className="mt-1 font-editorial text-3xl font-normal text-[#292D29] tracking-tight">
                The next 48 hours
              </h2>
            </div>
            <span className="rounded border border-[#E2E1D9] bg-[#ECEDE6] px-2 py-0.5 text-[11px] font-medium text-[#777A70]">
              {provenance.provider} · {provenance.data_kind.replace(/_/g, " ")}
            </span>
          </div>
          <p className="text-xs text-[#777A70] mt-1">{provenance.station_note}</p>
          <p className="text-[11px] text-[#777A70] mt-1">Times shown in {timezone} local time · {provenance.fetched_at ? `Last retrieved ${new Date(provenance.fetched_at).toLocaleString()}` : "Last retrieval unavailable"} · {provenance.is_expired ? "Expired forecast · values unavailable" : provenance.is_available === false ? "Forecast AQ data unavailable" : provenance.is_stale ? "Stale cached forecast" : provenance.is_cached ? "Cached" : "Live"}</p>
        </div>

        <div className="inline-flex rounded border border-[#E2E1D9] bg-white p-0.5 self-start shrink-0">
          <button
            type="button"
            onClick={() => setMetric("us_aqi")}
            className={`rounded-sm px-3 py-1 text-xs font-medium whitespace-nowrap transition-colors ${
              metric === "us_aqi"
                ? "bg-[#DCE5DA] text-[#315B46]"
                : "text-[#777A70] hover:text-[#292D29]"
            }`}
          >
            US AQI
          </button>
          <button
            type="button"
            onClick={() => setMetric("pm2_5")}
            className={`rounded-sm px-3 py-1 text-xs font-medium whitespace-nowrap transition-colors ${
              metric === "pm2_5"
                ? "bg-[#DCE5DA] text-[#315B46]"
                : "text-[#777A70] hover:text-[#292D29]"
            }`}
          >
            PM2.5 (µg/m³)
          </button>
        </div>
      </div>

      <div className="space-y-6 border-y border-[#E8E6DF] bg-transparent py-5 sm:py-7">
        {chartData.length === 0 || provenance.is_available === false ? (
          <div className="py-12 text-center text-sm text-[#777A70]">
            {provenance.is_expired
              ? "This saved forecast has expired. Forecast values and activity windows are unavailable until refreshed."
              : "Hourly forecast data is currently unavailable."}
          </div>
        ) : (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={chartData}
                margin={{ top: 10, right: 12, left: -12, bottom: 0 }}
              >
                <CartesianGrid
                  strokeDasharray="2 4"
                  vertical={false}
                  stroke="#E2E1D9"
                />
                <XAxis
                  dataKey="label"
                  stroke="#E2E1D9"
                  tick={{ fill: "#777A70", fontSize: 11 }}
                  minTickGap={30}
                />
                <YAxis
                  stroke="#E2E1D9"
                  tick={{ fill: "#777A70", fontSize: 11 }}
                />
                <Tooltip
                  content={({ active, payload }) => {
                    if (!active || !payload || !payload.length) return null;
                    const pt = payload[0].payload as HourlyForecastPoint & {
                      label: string;
                    };
                    return (
                      <div className="rounded border border-[#E2E1D9] bg-white p-3 text-xs shadow-sm space-y-1">
                        <p className="font-semibold text-[#292D29]">{pt.label}</p>
                        <p className="text-[#315B46]">
                          US AQI:{" "}
                          <strong className="tabular-nums">
                            {pt.us_aqi !== null ? pt.us_aqi : "Unavailable"}
                          </strong>{" "}
                          ({pt.category})
                        </p>
                        <p className="text-[#292D29] tabular-nums">
                          PM2.5:{" "}
                          {pt.pm2_5 !== null
                            ? `${pt.pm2_5.toFixed(1)} µg/m³`
                            : "Unavailable"}
                        </p>
                        <p className="text-[#777A70] tabular-nums">
                          Wind:{" "}
                          {pt.wind_speed_kmh !== null
                            ? `${pt.wind_speed_kmh.toFixed(1)} km/h`
                            : "N/A"}{" "}
                          • BLH:{" "}
                          {pt.boundary_layer_height_m !== null
                            ? `${pt.boundary_layer_height_m.toFixed(0)} m`
                            : "N/A"}
                        </p>
                      </div>
                    );
                  }}
                />
                {cleanWindows.map((win) => (
                  <ReferenceArea
                    key={`${win.start_time}-${win.end_time}`}
                    x1={formatHourLabel(win.start_time)}
                    x2={formatHourLabel(win.end_time)}
                    fill="#DCE5DA"
                    fillOpacity={0.65}
                    stroke="#315B46"
                    strokeOpacity={0.18}
                  />
                ))}
                <Line
                  type="monotone"
                  dataKey={metric}
                  stroke="#315B46"
                  strokeWidth={1.75}
                  dot={false}
                  activeDot={{ r: 4, fill: "#315B46", stroke: "#F7F6F2", strokeWidth: 2 }}
                  connectNulls={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}

        <div className="border-t border-[#E2E1D9] pt-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#315B46]">
              Shaded Lower-Pollution Outdoor Windows (Next 48h)
            </h3>
            <span className="hidden sm:inline-flex items-center gap-1.5 text-[11px] text-[#777A70]">
              <span className="w-3 h-2.5 inline-block bg-[#DCE5DA] border border-[#315B46]/25" />
              Cleaner forecast window
            </span>
          </div>

          {cleanWindows.length === 0 ? (
            <p className="text-xs text-[#777A70]">
              No lower-pollution windows could be identified from the available forecast.
            </p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {cleanWindows.map((win) => (
                <div
                  key={`${win.start_time}-${win.end_time}`}
                  className="rounded border border-[#E2E1D9] bg-[#F7F6F2] p-3.5 space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#292D29] tabular-nums">
                      <Clock className="w-3.5 h-3.5 text-[#315B46]" />
                      {formatForecastDate(win.start_time)} •{" "}
                      {formatTimeOnly(win.start_time)}–{formatTimeOnly(win.end_time)}
                    </span>
                    <span className="rounded border border-[#C4D3C1] bg-[#DCE5DA] px-2 py-0.5 text-[10px] font-medium text-[#315B46] tabular-nums">
                      Avg AQI {win.average_us_aqi ?? "N/A"}
                    </span>
                  </div>
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-[#315B46]">Why this period</p>
                  <p className="text-xs text-[#777A70] leading-relaxed">{win.note}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
