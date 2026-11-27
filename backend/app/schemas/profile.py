"""Household profile schemas (stored client-side in localStorage and sent per request)."""

from typing import Literal

from pydantic import BaseModel, Field

SensitivityGroup = Literal[
    "children",
    "older_adults",
    "asthma_respiratory",
    "cardiovascular",
    "pregnant",
    "outdoor_commuter",
]

CookingFuel = Literal["electric_induction", "natural_gas", "lpg", "solid_fuel_wood_coal", "unknown"]
CommuteMode = Literal["walk_bike", "public_transit", "car", "work_from_home", "mixed"]


class HouseholdProfile(BaseModel):
    """User household context used to personalize routines and indoor mitigation advice."""

    sensitivities: list[SensitivityGroup] = Field(default_factory=list)
    has_hepa_purifier: bool = False
    window_sealing: Literal["well_sealed", "average", "drafty"] = "average"
    cooking_fuel: CookingFuel = "unknown"
    has_kitchen_exhaust_hood: bool = False
    commute_mode: CommuteMode = "mixed"
    notes: str = Field(default="", max_length=300)
