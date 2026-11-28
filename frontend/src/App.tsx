import { useState } from "react";
import { AqiHero } from "./components/AqiHero";
import { DashboardSkeleton, ErrorBanner } from "./components/DashboardStates";
import { AdvisorStudio } from "./components/AdvisorStudio";
import { ForecastSection } from "./components/ForecastSection";
import { Header } from "./components/Header";
import { HouseholdProfileDrawer } from "./components/HouseholdProfileDrawer";
import { PollutantGrid } from "./components/PollutantGrid";
import { WeatherStagnationPanel } from "./components/WeatherStagnationPanel";
import { useAirQualityDashboard } from "./hooks/useAirQualityDashboard";
import { useHouseholdProfile } from "./hooks/useHouseholdProfile";

export function App() {
  const {
    location,
    report,
    loading,
    error,
    stale,
    refreshFailed,
    rateLimited,
    retryAllowed,
    lastUpdated,
    snapshotExpired,
    selectLocation,
    refresh,
  } =
    useAirQualityDashboard();
  const { profile, updateProfile, resetProfile } = useHouseholdProfile();
  const [profileOpen, setProfileOpen] = useState(false);

  return (
    <div className="min-h-screen bg-[#F7F6F2] text-[#292D29] flex flex-col">
      <Header
        location={location}
        report={report}
        loading={loading}
        stale={stale}
        retryAllowed={retryAllowed}
        profile={profile}
        onSelectLocation={selectLocation}
        onRefresh={refresh}
        onOpenProfile={() => setProfileOpen(true)}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto px-5 sm:px-8 lg:px-12 py-10 sm:py-14 space-y-14">
        {error && (
          <ErrorBanner
            message={error}
            onRetry={refresh}
            hasPreviousData={Boolean(report && report.current_provenance.is_available !== false)}
            rateLimited={rateLimited}
            retryAllowed={retryAllowed}
            lastUpdated={lastUpdated}
            hasExpiredData={snapshotExpired}
          />
        )}

        {loading && !report ? (
          <DashboardSkeleton />
        ) : report ? (
          <>
            <AqiHero report={report} profile={profile} stale={stale} refreshing={loading} />

            <PollutantGrid
              pollutants={report.pollutants}
              dominantPollutant={report.dominant_pollutant}
            />

            <WeatherStagnationPanel
              weather={report.weather}
              stagnationRisk={report.stagnation_risk}
              provenance={report.weather_provenance}
              refreshFailed={refreshFailed}
            />

            <ForecastSection
              forecast={report.hourly_forecast}
              cleanWindows={report.clean_air_windows}
              provenance={report.forecast_provenance}
              timezone={report.location.timezone}
            />

            <AdvisorStudio location={location} profile={profile} report={report} />
          </>
        ) : null}
      </main>

      <footer className="border-t border-[#E2E1D9] bg-[#ECEDE6]/60 py-5 px-4 sm:px-6 lg:px-8 text-xs text-[#777A70]">
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
          <p>
            AirAware AI • Telemetry &amp; 48h forecasts powered by Open-Meteo
            (gridded atmospheric model estimates, not physical monitoring stations).
          </p>
          <p>Informational environmental guidance only — not medical advice.</p>
        </div>
      </footer>

      <HouseholdProfileDrawer
        open={profileOpen}
        profile={profile}
        onClose={() => setProfileOpen(false)}
        onUpdate={updateProfile}
        onReset={resetProfile}
      />
    </div>
  );
}

export default App;
