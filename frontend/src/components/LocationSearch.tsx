import { useEffect, useRef, useState } from "react";
import { LocateFixed, Search, X } from "lucide-react";
import { ApiClientError, searchLocations } from "../api/client";
import type { LocationResult } from "../types/airQuality";

interface LocationSearchProps {
  currentLocation: LocationResult;
  onSelectLocation: (location: LocationResult) => void;
}

export function LocationSearch({
  currentLocation,
  onSelectLocation,
}: LocationSearchProps) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<LocationResult[]>([]);
  const [isOpen, setIsOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [geoError, setGeoError] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setResults([]);
      setSearchError(null);
      setSearching(false);
      return;
    }

    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setSearching(true);
      setSearchError(null);
      searchLocations(trimmed, controller.signal)
        .then((res) => {
          setResults(res.results);
          setIsOpen(true);
          setSearching(false);
        })
        .catch((err: unknown) => {
          if (err instanceof DOMException && err.name === "AbortError") return;
          setSearchError(
            err instanceof ApiClientError
              ? err.message
              : "City search failed. Check backend connection."
          );
          setResults([]);
          setIsOpen(true);
          setSearching(false);
        });
    }, 280);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query]);

  function handleSelect(loc: LocationResult) {
    onSelectLocation(loc);
    setQuery("");
    setIsOpen(false);
    setGeoError(null);
  }

  function handleUseGeolocation() {
    setGeoError(null);
    if (!("geolocation" in navigator)) {
      setGeoError("Browser geolocation is not supported on this device.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        onSelectLocation({
          name: "My Current Location",
          latitude: Number(pos.coords.latitude.toFixed(4)),
          longitude: Number(pos.coords.longitude.toFixed(4)),
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "auto",
        });
        setIsOpen(false);
      },
      () => {
        setGeoError("Location permission denied or unavailable.");
      },
      { timeout: 8000 }
    );
  }

  const trimmed = query.trim();

  return (
    <div ref={containerRef} className="relative w-full">
      <div className="flex gap-1.5">
        <div className="relative flex-1">
          <Search className="w-3.5 h-3.5 text-[#777A70] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={query}
            onFocus={() => setIsOpen(true)}
            onChange={(e) => {
              setQuery(e.target.value);
              setIsOpen(true);
            }}
            placeholder={`Search city (${currentLocation.name})`}
            aria-label="Search city for air quality"
            className="w-full rounded border border-[#E2E1D9] bg-white pl-8 pr-8 py-1.5 text-sm text-[#292D29] placeholder:text-[#777A70] focus:outline-none focus:border-[#315B46] transition-colors"
          />
          {query && (
            <button
              type="button"
              onClick={() => {
                setQuery("");
                setResults([]);
              }}
              aria-label="Clear search"
              className="absolute right-2 top-1/2 -translate-y-1/2 text-[#777A70] hover:text-[#292D29] p-0.5"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        <button
          type="button"
          onClick={handleUseGeolocation}
          title="Use browser location (requires permission)"
          className="inline-flex items-center justify-center gap-1.5 rounded border border-[#E2E1D9] bg-white px-2.5 py-1.5 text-xs font-medium text-[#292D29] hover:bg-[#ECEDE6] transition-colors shrink-0"
        >
          <LocateFixed className="w-3.5 h-3.5 text-[#315B46]" />
          <span className="hidden sm:inline">GPS</span>
        </button>
      </div>

      {geoError && (
        <p className="mt-1 text-xs text-[#9A3B26]" role="alert">
          {geoError}
        </p>
      )}

      {isOpen && (
        <div className="absolute z-40 mt-1.5 w-full rounded border border-[#E2E1D9] bg-white shadow-sm overflow-hidden">
          {trimmed.length < 2 ? (
            <div className="p-3 text-xs text-[#777A70]">
              Enter at least two characters to search available locations.
            </div>
          ) : searching ? (
            <div className="p-3.5 text-xs text-[#777A70]">
              Searching cities matching &ldquo;{trimmed}&rdquo;...
            </div>
          ) : searchError ? (
            <div className="p-3.5 text-xs text-[#9A3B26]" role="alert">
              {searchError}
            </div>
          ) : results.length === 0 ? (
            <div className="p-3.5 text-xs text-[#777A70]">
              No matching cities found for &ldquo;{trimmed}&rdquo;.
            </div>
          ) : (
            <ul className="divide-y divide-[#E2E1D9] max-h-64 overflow-y-auto">
              {results.map((item) => (
                <li key={`${item.name}-${item.latitude}-${item.longitude}`}>
                  <button
                    type="button"
                    onClick={() => handleSelect(item)}
                    className="w-full text-left px-3.5 py-2.5 hover:bg-[#F7F6F2] transition-colors flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-[#292D29] truncate">
                        {item.name}
                      </p>
                      <p className="text-xs text-[#777A70] truncate">
                        {[item.admin1, item.country].filter(Boolean).join(", ") ||
                          "Coordinates"}
                      </p>
                    </div>
                    <span className="text-[11px] text-[#777A70] shrink-0">
                      {item.timezone}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
