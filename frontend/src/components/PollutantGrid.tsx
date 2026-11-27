import type { PollutantReadings } from "../types/airQuality";

interface PollutantGridProps {
  pollutants: PollutantReadings;
  dominantPollutant: string | null;
}

const POLLUTANTS: {
  key: keyof PollutantReadings;
  label: string;
  name: string;
  sources: string;
}[] = [
  { key: "pm2_5", label: "PM2.5", name: "Fine particulate matter", sources: "Combustion, biomass and secondary haze" },
  { key: "pm10", label: "PM10", name: "Coarse particulate matter", sources: "Road dust, construction and smoke" },
  { key: "nitrogen_dioxide", label: "NO2", name: "Nitrogen dioxide", sources: "Traffic and fuel combustion" },
  { key: "ozone", label: "O3", name: "Ground-level ozone", sources: "Sunlight-driven atmospheric reactions" },
  { key: "carbon_monoxide", label: "CO", name: "Carbon monoxide", sources: "Incomplete combustion and idling" },
  { key: "sulphur_dioxide", label: "SO2", name: "Sulphur dioxide", sources: "Coal, oil and industrial boilers" },
];
const CELL_BORDERS = [
  "border-r border-b sm:border-r sm:border-b",
  "border-b sm:border-r sm:border-b",
  "border-r border-b sm:border-r-0 sm:border-b",
  "border-b sm:border-r sm:border-b-0",
  "border-r sm:border-r sm:border-b-0",
  "sm:border-r-0",
];

export function PollutantGrid({ pollutants, dominantPollutant }: PollutantGridProps) {
  return (
    <section id="pollutants" aria-label="Pollutant concentrations" className="space-y-5">
      <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-[#315B46]">The composition</p>
          <h2 className="mt-1 font-editorial text-3xl font-normal tracking-tight text-[#292D29]">Six signals in the air</h2>
        </div>
        <span className="text-[11px] text-[#777A70]">Modeled concentrations · µg/m³ · unavailable values remain unreported</span>
      </div>

      <div className="grid grid-cols-2 border-y border-[#E8E6DF] sm:grid-cols-3">
        {POLLUTANTS.map((pollutant, index) => {
          const value = pollutants[pollutant.key];
          const dominant = dominantPollutant === pollutant.label;
          return (
            <article key={pollutant.key} className={`min-h-36 border-[#E8E6DF] px-3 py-5 sm:px-5 sm:py-6 ${CELL_BORDERS[index]}`}>
              <div className="flex min-h-5 items-center justify-between gap-1">
                <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#315B46]">{pollutant.label}</span>
                {dominant && <span className="text-[9px] uppercase tracking-wide text-[#315B46]">Highest sub-index</span>}
              </div>
              <p className="mt-3 font-editorial text-3xl leading-none tracking-tight text-[#292D29] tabular-nums">
                {value === null ? <span className="text-base italic text-[#9A9C92]">Unavailable</span> : value.toFixed(1)}
                {value !== null && <span className="ml-1.5 font-sans text-[10px] text-[#777A70]">µg/m³</span>}
              </p>
              <p className="mt-2 text-[11px] font-medium text-[#292D29]">{pollutant.name}</p>
              <p className="mt-1 text-[10px] leading-4 text-[#777A70]">Common sources: {pollutant.sources}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}
