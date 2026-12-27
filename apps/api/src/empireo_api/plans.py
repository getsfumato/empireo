"""The plans Empireo sells: prices in USD and limits per month, from plans.json. See docs/plans.md. A
limit of null has no ceiling, and one that is missing is not part of the plan.

The web keeps a copy (apps/web/lib/plans.json); its tests fail when the two differ.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, NonNegativeInt

Limit = Literal[
    "private_brains",
    "storage_gb",
    "branches",
    "queries",
    "pages",
    "embedding_mtokens",
    "audio_minutes",
    "video_minutes",
    "ocr_pages",
]
Limits = dict[Limit, NonNegativeInt | None]


class Addon(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1, max_length=32)
    # false while what it sells is not built: it is announced, and cannot be put on sale
    available: bool
    month: NonNegativeInt
    limits: Limits


class Plan(Addon):
    year: NonNegativeInt


class Catalogue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    currency: Literal["USD"]
    plans: list[Plan]
    addons: list[Addon]
    # what one more unit costs, where it is decided
    over: dict[Limit, NonNegativeFloat]
    dedicated_from: NonNegativeInt


CATALOGUE = Catalogue.model_validate_json(Path(__file__).with_name("plans.json").read_text())
PLANS = {plan.id: plan for plan in CATALOGUE.plans}


def limits_of(plan: str | None, capabilities: Mapping[str, Any]) -> dict[str, int | None]:
    """What an account may use: its plan's limits, and over them whatever was given to this account."""
    known = PLANS.get(plan or "")
    limits: dict[str, int | None] = dict(known.limits) if known else {}
    for name, value in capabilities.items():
        if name in Limit.__args__ and (value is None or (type(value) is int and value >= 0)):
            limits[name] = value
    return limits
