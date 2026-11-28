import { AlertCircle, RefreshCw } from "lucide-react";

export function DashboardSkeleton() {
  return (
    <div
      className="space-y-8 animate-pulse"
      aria-busy="true"
      aria-label="Loading air quality data"
    >
      <div className="h-44 rounded border border-[#E2E1D9] bg-[#ECEDE6]" />
      <div className="h-64 rounded border border-[#E2E1D9] bg-[#ECEDE6]" />
      <div className="h-40 rounded border border-[#E2E1D9] bg-[#ECEDE6]" />
      <div className="h-72 rounded border border-[#E2E1D9] bg-[#ECEDE6]" />
    </div>
  );
}

interface ErrorBannerProps {
  message: string;
  onRetry: () => void;
  hasPreviousData?: boolean;
  rateLimited?: boolean;
  retryAllowed?: boolean;
  lastUpdated?: string | null;
  hasExpiredData?: boolean;
}

export function ErrorBanner({
  message,
  onRetry,
  hasPreviousData = false,
  rateLimited = false,
  retryAllowed = true,
  lastUpdated,
  hasExpiredData = false,
}: ErrorBannerProps) {
  return (
    <div
      role="alert"
      className="rounded border border-[#E3C9C2] bg-[#F4E7E3] p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="w-4 h-4 text-[#9A3B26] shrink-0 mt-0.5" />
        <div>
          <h2 className="text-sm font-semibold text-[#9A3B26]">
            {hasExpiredData
              ? "Saved Data Expired"
              : rateLimited
              ? hasPreviousData
                ? "Provider Rate-Limited — Showing Stale Data"
                : "Provider Temporarily Rate-Limited"
              : hasPreviousData
                ? "Refresh Failed — Showing Stale Data"
                : "Air Quality Data Unavailable"}
          </h2>
          <p className="text-xs sm:text-sm text-[#292D29] mt-1">
            {hasExpiredData
              ? "Saved environmental data is older than the display limit. Its readings are unavailable until a refresh succeeds."
              : rateLimited
              ? hasPreviousData
                ? "Open-Meteo is temporarily rate-limiting requests. Showing the last successful retrieval."
                : "Open-Meteo is temporarily rate-limiting requests. Air-quality readings may be unavailable; any available weather data is labeled separately."
              : hasPreviousData
                ? `${message} The displayed report is the last successful result and may be out of date.`
                : message}
          </p>
          {(hasPreviousData || hasExpiredData) && lastUpdated && (
            <p className="mt-1 text-xs text-[#777A70]">
              {hasExpiredData ? "Expired cached data · Last updated " : rateLimited ? "Cached data · Last updated " : "Last updated · "}
              {new Date(lastUpdated).toLocaleString()}
            </p>
          )}
          {rateLimited && !retryAllowed && (
            <p className="mt-1 text-xs text-[#777A70]">
              Retry is paused while the provider cooldown is active.
            </p>
          )}
        </div>
      </div>

      {retryAllowed && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center justify-center gap-1.5 rounded border border-[#9A3B26]/30 bg-white px-3.5 py-1.5 text-xs font-medium text-[#9A3B26] hover:bg-[#F7F6F2] transition-colors shrink-0"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}
