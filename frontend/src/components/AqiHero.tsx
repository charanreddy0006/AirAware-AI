import type { AirQualityReport, HouseholdProfile } from "../types/airQuality";
import { getAqiTheme, getDeterministicGuidance } from "../utils/aqi";

interface AqiHeroProps {
  report: AirQualityReport;
  profile: HouseholdProfile;
  stale: boolean;
  refreshing: boolean;
}

export function AqiHero({ report, profile, stale, refreshing }: AqiHeroProps) {
  const theme = getAqiTheme(report.category);
  const guidance = getDeterministicGuidance(report.category, profile);
  const staleAqi = Boolean(
    report.current_provenance.is_stale
    || (stale && report.current_provenance.is_available !== false && !report.weather_provenance?.is_stale)
  );
  const fetchedAt = report.current_provenance.fetched_at;

  return (
    <section
      id="overview"
      aria-label="Current Air Quality Overview"
      className="border-b border-[#E2E1D9] pb-8"
    >
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 pb-6 border-b border-[#E2E1D9]">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-[0.19em] text-[#315B46] mb-3">
            Air notes · {report.current_provenance.provider}
          </p>
          <h1 className="font-editorial text-3xl sm:text-4xl lg:text-[42px] font-normal tracking-tight text-[#292D29] leading-[1.15]">
            Understand the air around you.
          </h1>
        </div>

        <div className="text-xs text-[#777A70] md:text-right space-y-0.5 shrink-0">
          <p className="text-sm font-medium text-[#292D29]">
            {report.location.name}
            {report.location.country ? `, ${report.location.country}` : ""}
          </p>
          <p className="tabular-nums">
            {report.location.latitude.toFixed(2)}°N,{" "}
            {report.location.longitude.toFixed(2)}°E • {report.location.timezone}
          </p>
          <p className="tabular-nums">
            Observed {report.current_provenance.observed_at ?? "Unavailable"} · {staleAqi
              ? report.current_provenance.is_expired ? "Expired · unavailable" : "Stale"
              : refreshing
                ? "Refreshing"
              : report.current_provenance.is_cached
                ? "Cached"
                : "Live"}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 pt-7 items-start">
        <div className="lg:col-span-8 flex flex-col sm:flex-row sm:items-start gap-6 sm:gap-8">
          <div className="flex items-stretch gap-4 shrink-0">
            <div className={`w-1 rounded-full ${theme.accentBar}`} aria-hidden="true" />
            <div>
              <p className="text-[11px] font-medium uppercase tracking-[0.12em] text-[#777A70]">
                US AQI
              </p>
              <p className="font-editorial text-6xl sm:text-7xl font-normal tracking-tight text-[#292D29] tabular-nums leading-none mt-1">
                {report.current_us_aqi !== null ? report.current_us_aqi : "N/A"}
              </p>
              <p className="text-xs text-[#777A70] tabular-nums mt-2">
                EU AQI:{" "}
                <span className="text-[#292D29] font-medium">
                  {report.current_european_aqi !== null
                    ? report.current_european_aqi
                    : "Unavailable"}
                </span>
              </p>
            </div>
          </div>

          <div className="space-y-3 flex-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <span
                className={`inline-flex items-center rounded border px-2.5 py-0.5 text-xs font-medium ${theme.pillBg} ${theme.textColor} ${theme.pillBorder}`}
              >
                {report.category}
              </span>
              <span className="text-xs text-[#777A70]">
                Severity:{" "}
                <span className="text-[#292D29] font-medium capitalize">
                  {report.severity.replace("_", " ")}
                </span>
              </span>
              <span className="text-[#E2E1D9]">|</span>
              <span className="text-xs text-[#777A70]">
                Dominant Pollutant:{" "}
                <span className="text-[#292D29] font-medium">
                  {report.dominant_pollutant ?? "Unavailable"}
                </span>
              </span>
            </div>

            <p className="text-sm sm:text-[15px] text-[#292D29] leading-relaxed">
              {guidance}
            </p>
          </div>
        </div>

        <aside className="lg:col-span-4 border-t border-[#315B46] bg-[#E8E6DF]/45 p-4 text-xs sm:p-5">
          <div className="mb-3 flex items-center justify-between border-b border-[#D1D0C8] pb-2">
            <span className="font-medium uppercase tracking-wider text-[11px] text-[#315B46]">
              Data Provenance
            </span>
            <span className="text-[11px] text-[#777A70]">
              {report.current_provenance.provider} · {report.current_provenance.data_kind.replace(/_/g, " ")}
            </span>
          </div>
          <p className="text-[#292D29] leading-relaxed">
            {report.current_provenance.station_note}
          </p>
          <p className="text-[11px] text-[#777A70]">
            {report.current_provenance.is_available === false
              ? report.current_provenance.is_expired
                ? "Cached air-quality data expired · readings unavailable"
                : "No successful air-quality retrieval is available."
              : <>Last successful retrieval: {fetchedAt ? new Date(fetchedAt).toLocaleString() : "Unavailable"}
                {staleAqi ? " · Refresh failed; this report is stale" : refreshing ? " · Refresh in progress" : report.current_provenance.is_cached ? " · Cached air-quality data" : " · Retrieved live"}</>}
          </p>
          <p className="pt-2 border-t border-[#E2E1D9] text-[11px] text-[#777A70] leading-relaxed">
            {report.health_disclaimer}
          </p>
        </aside>
      </div>
    </section>
  );
}
