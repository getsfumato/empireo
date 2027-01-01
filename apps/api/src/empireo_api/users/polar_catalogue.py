"""Set up at Polar what Empireo sells: a product for each plan on sale, by the month and by the year, the meter that
charges storage over a plan (ADR-0018), and its price on each of them.

    uv run --project apps/api python -m empireo_api.users.polar_catalogue [--apply]

Without --apply it only says what is missing. Repeating it changes nothing. It ends with the settings to write down. Who
is subscribed already keeps the prices they subscribed to. It talks to the server in EMPIREO_POLAR_SERVER: with
"production" it makes the products that take real money.
"""

from __future__ import annotations

import asyncio
import json
import sys
from decimal import Decimal
from typing import Any

from polar.base import PolarClientError
from polar.v2026_10 import PolarAsync

from empireo_api.limits import STORAGE_OVER, pays_over
from empireo_api.plans import CATALOGUE, PLANS
from empireo_api.settings import Settings, enforce_billing, settings

MIB_PER_GB = 1024
MARK = "empireo"


def mapped_products(config: Settings | None = None) -> dict[str, str]:
    """Polar product id to plan, including the yearly product and anything retired."""
    config = config or settings
    sold = {product: plan for plan, product in config.polar_products.items()}
    yearly = {product: plan for plan, product in config.polar_yearly_products.items()}
    return {**sold, **yearly, **config.polar_retired_products}


def runtime_products(config: Settings | None = None) -> dict[str, Any]:
    """How the runtime plan maps at Polar. It stays unavailable until it is put on sale."""
    config = config or settings
    plan = PLANS["runtime"]
    return {
        "plan": "runtime",
        "month": plan.month,
        "year": plan.year,
        "available": plan.available,
        "monthly": config.polar_products.get("runtime"),
        "yearly": config.polar_yearly_products.get("runtime"),
    }


def unit_amount() -> str:
    """Cents per MiB-month, from the catalogue's dollars per GB-month."""
    return format((Decimal(str(CATALOGUE.over["storage_gb"])) * 100 / MIB_PER_GB).normalize(), "f")


async def _all(service: Any) -> list[Any]:
    found, page = [], 1
    while True:
        answer = await service.list(is_archived=False, page=page, limit=100)
        found += answer.items
        if page >= answer.pagination.max_page:
            return found
        page += 1


async def set_up(polar: PolarAsync, apply: bool) -> dict[str, Any]:
    """What was missing, in words, and the settings that go with it."""
    said: list[str] = []
    meter = next((m for m in await _all(polar.meters) if m.metadata.get(MARK) == STORAGE_OVER), None)
    if meter is None:
        said.append("the meter for storage over the plan")
        if apply:
            meter = await polar.meters.create(
                name="Storage over the plan",
                unit="custom",
                custom_label="GB-month",
                custom_multiplier=MIB_PER_GB,
                filter={
                    "conjunction": "and",
                    "clauses": [{"property": "name", "operator": "eq", "value": STORAGE_OVER}],
                },
                aggregation={"func": "sum", "property": "mib_months"},
                metadata={MARK: STORAGE_OVER},
            )
    meter_id = meter.id if meter else None
    price = {
        "amount_type": "metered_unit",
        "price_currency": "usd",
        "meter_id": meter_id,
        "unit_amount": unit_amount(),
    }

    def priced(product: Any) -> bool:
        ours = [p for p in product.prices if not p.is_archived and getattr(p, "meter_id", None) == meter_id]
        return meter_id is not None and [Decimal(p.unit_amount) for p in ours] == [Decimal(unit_amount())]

    products = dict(settings.polar_products)
    for plan in (p for p in CATALOGUE.plans if p.available and p.month and p.id not in products):
        mark = f"{plan.id}-month"
        made = next((p for p in await _all(polar.products) if p.metadata.get(MARK) == mark), None)
        if made is None:
            said.append(f"a product for {plan.id}, by the month")
            if apply:
                made = await polar.products.create(
                    name=f"Empireo {plan.id.capitalize()}",
                    recurring_interval="month",
                    prices=[{"amount_type": "fixed", "price_currency": "usd", "price_amount": plan.month * 100}],
                    metadata={MARK: mark},
                )
        if made is not None:
            products[plan.id] = made.id

    for plan, product_id in products.items():
        if not pays_over(plan):
            continue
        product = await polar.products.get(product_id)
        if priced(product):
            continue
        said.append(f"the price of storage on {plan}, by the month")
        if apply:
            kept = [
                {"id": p.id} for p in product.prices if not p.is_archived and getattr(p, "meter_id", None) != meter_id
            ]
            await polar.products.update(product_id, prices=[*kept, price])

    yearly = dict(settings.polar_yearly_products)
    for plan in (p for p in CATALOGUE.plans if p.available and p.year and p.id not in yearly):
        mark = f"{plan.id}-year"
        made = next((p for p in await _all(polar.products) if p.metadata.get(MARK) == mark), None)
        if made is None:
            said.append(f"a product for {plan.id}, by the year")
            if apply:
                fixed = {"amount_type": "fixed", "price_currency": "usd", "price_amount": plan.year * 100}
                made = await polar.products.create(
                    name=f"Empireo {plan.id.capitalize()}, yearly",
                    recurring_interval="year",
                    meter_interval="month",
                    prices=[fixed, price] if pays_over(plan.id) else [fixed],
                    metadata={MARK: mark},
                )
        if made is not None:
            yearly[plan.id] = made.id
    retired = dict(settings.polar_retired_products)
    for plan, product_id in yearly.items():
        if not pays_over(plan):
            continue
        product = await polar.products.get(product_id)
        if product.meter_interval == "month" and priced(product):
            continue
        # charged with the year it would arrive all at once, and Polar only takes a monthly cycle on a new product
        mark = f"{plan}-year"
        ready = [p for p in await _all(polar.products) if p.metadata.get(MARK) == mark and p.meter_interval == "month"]
        made = next((p for p in ready if priced(p)), None)
        if made is None:
            said.append(f"a yearly product for {plan} that charges storage by the month")
            if apply:
                made = await polar.products.create(
                    name=product.name,
                    description=product.description,
                    visibility=product.visibility,
                    trial_interval=product.trial_interval,
                    trial_interval_count=product.trial_interval_count,
                    recurring_interval="year",
                    meter_interval="month",
                    prices=[
                        {
                            "amount_type": "fixed",
                            "price_currency": "usd",
                            "price_amount": PLANS[plan].year * 100,
                        },
                        price,
                    ],
                    metadata={MARK: mark},
                )
                if product.benefits:
                    said.append(f"the benefits of the yearly product for {plan}, to be added at Polar by hand")
        if made is not None:
            yearly[plan], retired[product_id] = made.id, plan
    return {"missing": said, "meter": meter_id, "products": products, "yearly": yearly, "retired": retired}


async def main(apply: bool) -> None:
    from empireo_api.users.subscriptions import polar_client

    enforce_billing(settings)
    async with polar_client(settings) as polar:
        if polar is None:
            raise SystemExit("billing is off: set EMPIREO_BILLING_ENABLED and the token first")
        try:
            done = await set_up(polar, apply)
        except PolarClientError as exc:
            if exc.status_code != 403:
                raise
            raise SystemExit("the Polar token may not do it: it needs meters:write and products:write") from None
    for what in done["missing"]:
        print("made" if apply else "missing", what, sep=": ")
    if not done["missing"]:
        print("nothing is missing")
    if done["meter"] is None:
        print("run it with --apply to make it")
        return
    print(f"EMPIREO_POLAR_PRODUCTS={json.dumps(done['products'])}")
    print(f"EMPIREO_POLAR_STORAGE_METER={done['meter']}")
    if done["yearly"]:
        print(f"EMPIREO_POLAR_YEARLY_PRODUCTS={json.dumps(done['yearly'])}")
    if done["retired"]:
        print(f"EMPIREO_POLAR_RETIRED_PRODUCTS={json.dumps(done['retired'])}")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv[1:]))
