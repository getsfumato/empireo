"""The catalogue: what a plan costs and gives."""

from __future__ import annotations

import pytest
from empireo_api.plans import CATALOGUE, PLANS, limits_of
from empireo_api.settings import Settings, enforce_billing


def test_prices():
    assert {p.id: (p.month, p.year) for p in CATALOGUE.plans} == {
        "free": (0, 0), "registry": (7, 70), "runtime": (15, 150), "complete": (29, 290)
    }  # fmt: skip
    assert PLANS["runtime"].available is False
    assert PLANS["runtime"].limits == {"queries": 10000, "pages": 500, "embedding_mtokens": 10}
    # a year is never dearer than ten months
    assert all(p.year <= p.month * 10 for p in CATALOGUE.plans)


def test_the_complete_plan_holds_every_other():
    complete = PLANS["complete"].limits
    for other in [*CATALOGUE.plans, *CATALOGUE.addons]:
        for name, limit in other.limits.items():
            assert name in complete, (other.id, name)
            assert complete[name] is None or (limit is not None and complete[name] >= limit), (other.id, name)


def test_limits_of_an_account():
    assert limits_of("registry", {}) == PLANS["registry"].limits
    # given by hand, over the plan's; what is not a limit is left out
    assert limits_of("registry", {"storage_gb": 100, "registry.egress": 5, "pages": "many"})["storage_gb"] == 100
    assert "pages" not in limits_of("registry", {"pages": "many"})
    assert limits_of("registry", {"storage_gb": -1}) == PLANS["registry"].limits
    assert limits_of("a plan of before", {}) == {} == limits_of(None, {})


@pytest.mark.parametrize("plan", ["free", "runtime", "complete", "gold"])
def test_only_what_exists_is_sold(plan):
    on = {"billing_enabled": True, "polar_access_token": "t", "polar_webhook_secret": "s"}
    enforce_billing(Settings(_env_file=None, **on, polar_products={"registry": "p1"}))
    with pytest.raises(RuntimeError, match="plans.json"):
        enforce_billing(Settings(_env_file=None, **on, polar_products={plan: "p1"}))
