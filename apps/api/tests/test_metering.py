"""Storage over a paid plan: what a day adds, how it reaches Polar, and what sets it up there (ADR-0018)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from empireo_api import limits
from empireo_api.db import Brain, Project, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import BrainFootprint, Entitlement, Subscription, UsageEvent
from empireo_api.settings import settings
from empireo_api.users.metering import drift, send_usage
from empireo_api.users.polar_catalogue import set_up, unit_amount
from empireo_api.users.service import close_account
from polar.v2026_10 import PolarAsync, outputs
from sqlalchemy import select, update

from tests.fake_polar import FakePolar, sample
from tests.test_projects import onboard

GB = limits.GB


@pytest.fixture
async def polar():
    fake = FakePolar()
    async with PolarAsync("polar_oat_test", base_url=fake.url, event_queue=None) as client:
        fake.client = client
        yield fake
    fake.close()


@pytest.fixture
async def paying(client, auth, session_factory, monkeypatch):
    """alice pays for the registry plan at Polar and holds 45 GB, 20 over it."""
    monkeypatch.setattr(settings, "billing_enabled", True)
    monkeypatch.setattr(settings, "polar_storage_meter", "meter-1")
    headers = await onboard(client, auth, "alice")
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.handle == "alice"))
        project = Project(owner_user_id=user.id, slug="p", name="p")
        session.add_all([project, Entitlement(user_id=user.id, plan="registry", source="polar", capabilities={})])
        paid = {"plan": "registry", "status": "active", "metered": True}
        session.add(Subscription(user_id=user.id, polar_id="sub-1", **paid))
        await session.flush()
        brain = Brain(project_id=project.id, slug="b", repository="localhost:5050/alice/p-b")
        session.add(brain)
        await session.flush()
        session.add(BrainFootprint(brain_id=brain.id, blobs={"x": 45 * GB}, branches=0, measured_at=utcnow()))
        await session.commit()
    return headers


async def over(session) -> list[UsageEvent]:
    named = select(UsageEvent).where(UsageEvent.name == limits.STORAGE_OVER).order_by(UsageEvent.occurred_at)
    return list(await session.scalars(named.execution_options(populate_existing=True)))


async def test_a_month_over_the_plan_adds_up_to_its_gb_months(paying, session_factory):
    async with session_factory() as session:
        for day in range(1, 32):
            at = datetime(2027, 1, day, 23, 17, tzinfo=UTC)
            await limits.record_holdings(session, at)
            await limits.record_holdings(session, at)  # the hourly job comes again
        rows = await over(session)
    assert len(rows) == 31
    # 20 GB for a whole month, never more than that, and a cent less at most
    cents = sum(row.quantity for row in rows) * float(unit_amount())
    assert 99 < cents <= 100


@pytest.mark.parametrize("change", ["billing", "meter", "source", "plan", "before", "limit", "room"])
async def test_nothing_is_charged_without_a_plan_paid_at_polar(paying, session_factory, monkeypatch, client, change):
    values = {"source": {"source": "manual"}, "plan": {"plan": "free"}, "limit": {"capabilities": {"storage_gb": None}}}
    async with session_factory() as session:
        if change == "billing":
            monkeypatch.setattr(settings, "billing_enabled", False)
        elif change == "meter":
            monkeypatch.setattr(settings, "polar_storage_meter", None)
        elif change == "before":
            await session.execute(update(Subscription).values(metered=False))
        elif change == "room":
            await session.execute(update(BrainFootprint).values(blobs={"x": 25 * GB}))
        else:
            await session.execute(update(Entitlement).values(**values[change]))
        await session.commit()
        await limits.record_holdings(session)
        assert await over(session) == []
    if change in ("billing", "meter", "source", "plan", "before"):
        assert (await client.get("/api/me/billing", headers=paying)).json()["held"]["over_price"] is None


async def test_an_old_count_is_not_charged(paying, session_factory):
    async with session_factory() as session:
        await session.execute(update(BrainFootprint).values(measured_at=utcnow() - timedelta(days=2)))
        await session.commit()
        await limits.record_holdings(session, utcnow().replace(hour=23))
        names = list(await session.scalars(select(UsageEvent.name)))
    assert names == ["registry.storage_snapshot"]


async def test_a_subscription_says_whether_it_has_the_price(client, paying, app, polar, monkeypatch, session_factory):
    old, meter = "22222222-2222-4222-8222-222222222222", {"meter_id": "meter-1"}
    app.state.polar = polar.client
    monkeypatch.setattr(settings, "polar_retired_products", {old: "registry"})
    async with session_factory() as session:
        user = str(await session.scalar(select(User.id)))
    polar.pay(user, id="sub-1", product_id=old, meters=[])
    # a product taken off the offer still gives its plan
    out = (await client.post("/api/me/billing/refresh", headers=paying)).json()
    assert (out["plan"], out["status"], out["metered"]) == ("registry", "active", False)
    assert (await client.get("/api/me/billing", headers=paying)).json()["plan"] == "registry"
    polar.subscriptions[user]["meters"] = [sample(outputs.CustomerStateSubscriptionMeter, **meter)]
    assert (await client.post("/api/me/billing/refresh", headers=paying)).json()["metered"] is True


async def test_what_never_reached_polar_is_said(paying, session_factory, polar, caplog):
    async with session_factory() as session:
        await add_days(session, range(40, 42))
        await drift(session, polar.client, "meter-1")
    assert "2 days of storage did not reach Polar" in caplog.text


async def test_the_billing_page_knows_the_price(client, paying):
    held = (await client.get("/api/me/billing", headers=paying)).json()["held"]
    assert held["pays_over"] is True and held["over_price"] == 0.05


async def test_each_day_reaches_polar_once(paying, session_factory, polar):
    async with session_factory() as session:
        await limits.record_holdings(session)
        polar.down = True
        assert await send_usage(session, polar.client) == 0
        polar.down = False
        assert await send_usage(session, polar.client) == 1 and await send_usage(session, polar.client) == 0
        row = (await over(session))[0]
        # an answer that was lost: it goes again and Polar keeps one
        await session.execute(update(UsageEvent).values(sent_at=None))
        await session.commit()
        assert await send_usage(session, polar.client) == 1
    assert list(polar.events) == [row.external_id]
    event = polar.events[row.external_id]
    assert event["external_customer_id"] == str(row.user_id) and event["metadata"] == {"mib_months": row.quantity}
    assert datetime.fromisoformat(event["timestamp"]) == row.occurred_at


async def add_days(session, days: range) -> None:
    owner = await session.scalar(select(User.id))
    for n in days:
        at = utcnow() - timedelta(days=n)
        session.add(
            UsageEvent(
                user_id=owner, name=limits.STORAGE_OVER, quantity=10, external_id=f"d{n}", details={}, occurred_at=at
            )
        )
    await session.commit()


async def test_one_invalid_day_does_not_hold_up_the_rest(paying, session_factory, polar, monkeypatch):
    monkeypatch.setattr("empireo_api.users.metering.BATCH", 3)
    polar.invalid = {"d2"}
    async with session_factory() as session:
        await add_days(session, range(1, 8))
        await add_days(session, range(31, 32))  # too old
        assert await send_usage(session, polar.client) == 6
    assert set(polar.events) == {"d1", "d3", "d4", "d5", "d6", "d7"}


async def test_a_closed_account_sends_nothing_more(paying, session_factory, polar):
    async with session_factory() as session:
        await limits.record_holdings(session)
        user = await session.scalar(select(User))
        ident = str(user.id)
        await close_account(session, user)
        assert await send_usage(session, polar.client) == 0
        assert ident not in (await over(session))[0].external_id


async def test_a_difference_with_polar_is_said(paying, session_factory, polar, caplog):
    async with session_factory() as session:
        await add_days(session, range(2, 6))
        await send_usage(session, polar.client)
        assert await drift(session, polar.client, "meter-1") == 0 and not caplog.records
        await session.execute(update(UsageEvent).where(UsageEvent.external_id == "d3").values(quantity=4))
        await session.commit()
        assert await drift(session, polar.client, "meter-1") == 6 and "+6" in caplog.text


async def test_setting_up_polar_once(polar, monkeypatch):
    fixed = {"amount_type": "fixed", "price_currency": "usd"}
    month = polar.make("products", {"name": "m", "prices": [{**fixed, "price_amount": 700}]})
    year = polar.make("products", {"name": "y", "prices": [{**fixed, "price_amount": 7000}]})
    monkeypatch.setattr(settings, "polar_products", {"registry": month["id"]})
    monkeypatch.setattr(settings, "polar_yearly_products", {"registry": year["id"]})

    said = await set_up(polar.client, apply=False)
    assert len(said["missing"]) == 3 and {method for method, *_ in polar.asked} == {"GET"}

    done = await set_up(polar.client, apply=True)
    assert [p["amount_type"] for p in month["prices"]] == ["fixed", "metered_unit"]
    made = polar.made["products"][done["yearly"]["registry"]]
    assert made["id"] != year["id"] and made["meter_interval"] == "month" and made["recurring_interval"] == "year"
    assert [p.get("price_amount") for p in made["prices"]] == [7000, None]
    assert made["prices"][1]["unit_amount"] == "0.0048828125" and made["prices"][1]["meter_id"] == done["meter"]

    assert done["retired"] == {year["id"]: "registry"}
    # again, before and after writing the settings down
    assert (await set_up(polar.client, apply=True)) == {**done, "missing": []}
    monkeypatch.setattr(settings, "polar_yearly_products", done["yearly"])
    monkeypatch.setattr(settings, "polar_retired_products", done["retired"])
    assert (await set_up(polar.client, apply=True)) == {**done, "missing": []}
    assert len(polar.made["products"]) == 3 and len(polar.made["meters"]) == 1


async def test_making_every_product_from_nothing(polar, monkeypatch):
    monkeypatch.setattr(settings, "polar_products", {})
    done = await set_up(polar.client, apply=True)
    made = polar.made["products"]
    month, year = made[done["products"]["registry"]], made[done["yearly"]["registry"]]
    assert set(done["products"]) == set(done["yearly"]) == {"registry"}  # what is not built is not sold
    assert [p.get("price_amount") for p in month["prices"]] == [700, None] and month["recurring_interval"] == "month"
    assert [p.get("price_amount") for p in year["prices"]] == [7000, None] and year["meter_interval"] == "month"
    assert done["retired"] == {}
    assert (await set_up(polar.client, apply=True)) == {**done, "missing": []}
    assert len(made) == 2
