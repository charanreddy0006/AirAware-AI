import { useState } from "react";
import { Menu, RefreshCw, Users, X } from "lucide-react";
import type { AirQualityReport, HouseholdProfile, LocationResult } from "../types/airQuality";
import { LocationSearch } from "./LocationSearch";

interface HeaderProps {
  location: LocationResult;
  report: AirQualityReport | null;
  loading: boolean;
  stale: boolean;
  retryAllowed: boolean;
  profile: HouseholdProfile;
  onSelectLocation: (loc: LocationResult) => void;
  onRefresh: () => void;
  onOpenProfile: () => void;
}

export function Header({
  location,
  report,
  loading,
  stale,
  retryAllowed,
  profile,
  onSelectLocation,
  onRefresh,
  onOpenProfile,
}: HeaderProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const sensitivityCount = profile.sensitivities.length;
  const dataStatus = report?.current_provenance.is_available === false
    ? report.weather_provenance?.is_available
      ? "Partial"
      : "Unavailable"
    : stale
    ? "Stale"
    : loading
      ? "Refreshing"
      : !report
        ? "Unavailable"
        : report.current_provenance.is_cached
          ? "Cached"
          : "Live";
  const retrievedAt = report?.current_provenance.fetched_at;

  return (
    <header className="relative z-40 border-b border-[#E8E6DF] bg-[#F7F6F2]">
      <div className="max-w-7xl mx-auto px-5 sm:px-8 lg:px-12 py-4">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-6 min-w-0">
            <a href="#overview" className="flex items-center gap-2 shrink-0">
              <span
                className="w-2 h-2 rounded-full bg-[#315B46]"
                aria-hidden="true"
              />
              <span className="font-editorial text-xl font-medium tracking-tight text-[#292D29]">
                AirAware AI
              </span>
            </a>

            <nav
              aria-label="Primary sections"
              className="hidden 2xl:flex items-center gap-4 text-xs font-medium text-[#777A70] whitespace-nowrap"
            >
              <a href="#overview" className="hover:text-[#292D29] transition-colors">
                Overview
              </a>
              <a href="#pollutants" className="hover:text-[#292D29] transition-colors">
                Pollutants
              </a>
              <a href="#meteorology" className="hover:text-[#292D29] transition-colors">
                Meteorology
              </a>
              <a href="#forecast" className="hover:text-[#292D29] transition-colors">
                48h Forecast
              </a>
              <a href="#advisors" className="hover:text-[#292D29] transition-colors">
                Field Guides
              </a>
            </nav>
          </div>

          <div className="hidden 2xl:block flex-1 min-w-[240px] max-w-sm">
            <LocationSearch
              currentLocation={location}
              onSelectLocation={onSelectLocation}
            />
          </div>

          <div className="hidden lg:flex items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading || !retryAllowed}
              aria-label="Refresh air quality data"
              className="inline-flex items-center gap-1.5 rounded border border-[#E2E1D9] bg-white px-2.5 py-1.5 text-xs font-medium text-[#292D29] hover:bg-[#ECEDE6] disabled:opacity-50 transition-colors"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 text-[#315B46] ${loading ? "animate-spin" : ""}`}
              />
              <span>Refresh</span>
            </button>

            <button
              type="button"
              onClick={onOpenProfile}
              className={`inline-flex items-center gap-1.5 rounded border px-3 py-1.5 text-xs font-medium transition-colors ${
                sensitivityCount > 0
                  ? "border-[#315B46]/40 bg-[#DCE5DA] text-[#292D29]"
                  : "border-[#E2E1D9] bg-white text-[#292D29] hover:bg-[#ECEDE6]"
              }`}
            >
              <Users className="w-3.5 h-3.5 text-[#315B46]" />
              <span>Household</span>
              {sensitivityCount > 0 && (
                <span className="text-[11px] font-semibold text-[#315B46] tabular-nums">
                  ({sensitivityCount})
                </span>
              )}
            </button>
          </div>

          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-label="Toggle navigation menu"
            className="2xl:hidden inline-flex items-center justify-center rounded border border-[#E2E1D9] bg-white p-1.5 text-[#292D29]"
          >
            {mobileMenuOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
          </button>
        </div>

        <div className="mt-2.5 2xl:hidden">
          <LocationSearch
            currentLocation={location}
            onSelectLocation={onSelectLocation}
          />
        </div>

        {mobileMenuOpen && (
          <div className="mt-3 border-t border-[#E2E1D9] pt-3 2xl:hidden">
            <nav aria-label="Compact primary sections" className="flex flex-wrap gap-x-5 gap-y-2 text-xs font-medium text-[#777A70]">
              {[["Overview", "#overview"], ["Pollutants", "#pollutants"], ["Meteorology", "#meteorology"], ["48h Forecast", "#forecast"], ["Field Guides", "#advisors"]].map(([label, href]) => (
                <a key={href} href={href} onClick={() => setMobileMenuOpen(false)} className="hover:text-[#292D29]">{label}</a>
              ))}
            </nav>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs text-[#777A70] tabular-nums">
                {report
                  ? `${dataStatus} | Retrieved ${retrievedAt ? new Date(retrievedAt).toLocaleString() : "Unavailable"}`
                  : "Awaiting telemetry..."}
              </div>
              <div className="flex lg:hidden items-center gap-2">
                <button type="button" onClick={onRefresh} disabled={loading || !retryAllowed} className="inline-flex items-center gap-1 rounded border border-[#E2E1D9] bg-white px-2.5 py-1 text-xs text-[#292D29]">
                  <RefreshCw className={`w-3 h-3 text-[#315B46] ${loading ? "animate-spin" : ""}`} /> Refresh
                </button>
                <button type="button" onClick={() => { setMobileMenuOpen(false); onOpenProfile(); }} className="inline-flex items-center gap-1 rounded border border-[#E2E1D9] bg-white px-2.5 py-1 text-xs text-[#292D29]">
                  <Users className="w-3 h-3 text-[#315B46]" /> Household ({sensitivityCount})
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </header>
  );
}
