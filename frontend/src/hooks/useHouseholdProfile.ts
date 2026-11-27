import { useCallback, useState } from "react";
import type { HouseholdProfile } from "../types/airQuality";

const STORAGE_KEY = "airaware:household-profile:v1";

export const DEFAULT_HOUSEHOLD_PROFILE: HouseholdProfile = {
  sensitivities: [],
  has_hepa_purifier: false,
  window_sealing: "average",
  cooking_fuel: "unknown",
  has_kitchen_exhaust_hood: false,
  commute_mode: "mixed",
  notes: "",
};

function loadProfile(): HouseholdProfile {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_HOUSEHOLD_PROFILE;
    const parsed = JSON.parse(raw) as Partial<HouseholdProfile>;
    return {
      ...DEFAULT_HOUSEHOLD_PROFILE,
      ...parsed,
      sensitivities: Array.isArray(parsed.sensitivities) ? parsed.sensitivities : [],
    };
  } catch {
    return DEFAULT_HOUSEHOLD_PROFILE;
  }
}

export function useHouseholdProfile() {
  const [profile, setProfile] = useState<HouseholdProfile>(loadProfile);

  const updateProfile = useCallback((next: HouseholdProfile) => {
    setProfile(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage quota errors cleanly
    }
  }, []);

  const resetProfile = useCallback(() => {
    updateProfile(DEFAULT_HOUSEHOLD_PROFILE);
  }, [updateProfile]);

  return { profile, updateProfile, resetProfile };
}
