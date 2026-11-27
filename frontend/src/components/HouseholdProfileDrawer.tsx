import { Check, RotateCcw, Users, X } from "lucide-react";
import type {
  CommuteMode,
  CookingFuel,
  HouseholdProfile,
  SensitivityGroup,
} from "../types/airQuality";

interface HouseholdProfileDrawerProps {
  open: boolean;
  profile: HouseholdProfile;
  onClose: () => void;
  onUpdate: (next: HouseholdProfile) => void;
  onReset: () => void;
}

const SENSITIVITY_OPTIONS: { id: SensitivityGroup; label: string; detail: string }[] = [
  { id: "children", label: "Children", detail: "Developing lungs & school commute" },
  { id: "older_adults", label: "Older Adults", detail: "65+ age group" },
  {
    id: "asthma_respiratory",
    label: "Asthma / Respiratory",
    detail: "Heightened PM2.5 & NO2 sensitivity",
  },
  { id: "cardiovascular", label: "Cardiovascular", detail: "Heart & vascular sensitivity" },
  { id: "pregnant", label: "Pregnant", detail: "Extra fine-particulate precaution" },
  { id: "outdoor_commuter", label: "Outdoor Commuter", detail: "Walking, cycling, transit" },
];

export function HouseholdProfileDrawer({
  open,
  profile,
  onClose,
  onUpdate,
  onReset,
}: HouseholdProfileDrawerProps) {
  if (!open) return null;

  function toggleSensitivity(group: SensitivityGroup) {
    const exists = profile.sensitivities.includes(group);
    const next = exists
      ? profile.sensitivities.filter((s) => s !== group)
      : [...profile.sensitivities, group];
    onUpdate({ ...profile, sensitivities: next });
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-[#292D29]/30 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="Household Profile Settings"
    >
      <div className="w-full max-w-md bg-[#F7F6F2] border-l border-[#E2E1D9] h-full overflow-y-auto p-6 space-y-6">
        <div className="flex items-start justify-between border-b border-[#E2E1D9] pb-4">
          <div className="flex items-start gap-2.5">
            <Users className="w-4 h-4 text-[#315B46] mt-1" />
            <div>
              <h2 className="font-editorial text-xl font-normal text-[#292D29]">
                Household Profile
              </h2>
              <p className="text-xs text-[#777A70]">
                Stored locally in browser (localStorage)
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close household profile"
            className="rounded border border-transparent p-1 text-[#777A70] hover:border-[#E2E1D9] hover:bg-white hover:text-[#292D29] transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-3">
          <p className="text-[11px] font-medium uppercase tracking-wider text-[#777A70]">
            Household Members &amp; Sensitivities
          </p>
          <div className="divide-y divide-[#E2E1D9] rounded border border-[#E2E1D9] bg-white overflow-hidden">
            {SENSITIVITY_OPTIONS.map((opt) => {
              const active = profile.sensitivities.includes(opt.id);
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => toggleSensitivity(opt.id)}
                  className={`w-full text-left px-3.5 py-2.5 transition-colors flex items-center justify-between gap-3 ${
                    active ? "bg-[#DCE5DA]" : "bg-white hover:bg-[#F7F6F2]"
                  }`}
                >
                  <div>
                    <p className="text-sm font-medium text-[#292D29]">{opt.label}</p>
                    <p className="text-xs text-[#777A70]">{opt.detail}</p>
                  </div>
                  <span
                    className={`w-4 h-4 rounded-sm border flex items-center justify-center shrink-0 ${
                      active
                        ? "border-[#315B46] bg-[#315B46] text-white"
                        : "border-[#E2E1D9] bg-white"
                    }`}
                  >
                    {active && <Check className="w-3 h-3" />}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="space-y-4 border-t border-[#E2E1D9] pt-5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-[#777A70]">
            Home &amp; Commute Context
          </p>

          <label className="flex items-center justify-between gap-3 rounded border border-[#E2E1D9] bg-white p-3 cursor-pointer">
            <div>
              <p className="text-sm font-medium text-[#292D29]">HEPA Air Purifier</p>
              <p className="text-xs text-[#777A70]">
                Available in primary living or sleeping room
              </p>
            </div>
            <input
              type="checkbox"
              checked={profile.has_hepa_purifier}
              onChange={(e) =>
                onUpdate({ ...profile, has_hepa_purifier: e.target.checked })
              }
              className="h-4 w-4 accent-[#315B46]"
            />
          </label>

          <label className="flex items-center justify-between gap-3 rounded border border-[#E2E1D9] bg-white p-3 cursor-pointer">
            <div>
              <p className="text-sm font-medium text-[#292D29]">Kitchen Exhaust Hood</p>
              <p className="text-xs text-[#777A70]">Vented cooking exhaust available</p>
            </div>
            <input
              type="checkbox"
              checked={profile.has_kitchen_exhaust_hood}
              onChange={(e) =>
                onUpdate({ ...profile, has_kitchen_exhaust_hood: e.target.checked })
              }
              className="h-4 w-4 accent-[#315B46]"
            />
          </label>

          <div className="space-y-1.5">
            <label className="text-xs text-[#292D29] font-medium block">
              Window Sealing
            </label>
            <select
              value={profile.window_sealing}
              onChange={(e) =>
                onUpdate({
                  ...profile,
                  window_sealing: e.target.value as HouseholdProfile["window_sealing"],
                })
              }
              className="w-full rounded border border-[#E2E1D9] bg-white px-3 py-2 text-sm text-[#292D29] focus:outline-none focus:border-[#315B46]"
            >
              <option value="well_sealed">Well sealed (modern / weatherstripped)</option>
              <option value="average">Average sealing</option>
              <option value="drafty">Drafty / older frames</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs text-[#292D29] font-medium block">
              Primary Cooking Fuel
            </label>
            <select
              value={profile.cooking_fuel}
              onChange={(e) =>
                onUpdate({
                  ...profile,
                  cooking_fuel: e.target.value as CookingFuel,
                })
              }
              className="w-full rounded border border-[#E2E1D9] bg-white px-3 py-2 text-sm text-[#292D29] focus:outline-none focus:border-[#315B46]"
            >
              <option value="unknown">Prefer not to say / Unknown</option>
              <option value="electric_induction">Electric / Induction</option>
              <option value="lpg">LPG Cylinder</option>
              <option value="natural_gas">Piped Natural Gas</option>
              <option value="solid_fuel_wood_coal">Solid Fuel (Wood / Coal)</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs text-[#292D29] font-medium block">
              Primary Commute Mode
            </label>
            <select
              value={profile.commute_mode}
              onChange={(e) =>
                onUpdate({
                  ...profile,
                  commute_mode: e.target.value as CommuteMode,
                })
              }
              className="w-full rounded border border-[#E2E1D9] bg-white px-3 py-2 text-sm text-[#292D29] focus:outline-none focus:border-[#315B46]"
            >
              <option value="mixed">Mixed</option>
              <option value="walk_bike">Walk / Bicycle / Two-wheeler</option>
              <option value="public_transit">Public Transit</option>
              <option value="car">Car</option>
              <option value="work_from_home">Work from Home</option>
            </select>
          </div>
        </div>

        <div className="flex items-center justify-between gap-3 pt-4 border-t border-[#E2E1D9]">
          <button
            type="button"
            onClick={onReset}
            className="inline-flex items-center gap-1.5 rounded border border-[#E2E1D9] bg-white px-3 py-2 text-xs font-medium text-[#777A70] hover:text-[#292D29] hover:bg-[#ECEDE6] transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset Defaults
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded bg-[#315B46] px-4 py-2 text-xs font-medium text-white hover:bg-[#274938] transition-colors"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  );
}
