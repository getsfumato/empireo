from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from empireo_api.db import ClosedAccount, User
from empireo_api.db.models import Entitlement
from empireo_api.main import app as real_app
from empireo_api.main import lifespan
from empireo_api.plans import PLANS
from empireo_api.settings import Settings, enforce_billing, settings
from empireo_api.users import subscriptions
from empireo_api.users.service import close_account, settle_customers
from empireo_api.users.subscriptions import polar_from_settings
from polar.v2026_10 import PolarAsync
from sqlalchemy import select, update

from tests.fake_polar import PRODUCT, SECRET, FakePolar
from tests.test_projects import onboard

YEARLY = "22222222-2222-4222-8222-222222222222"


@pytest.fixture
async def polar(app, monkeypatch):
    monkeypatch.setattr(settings, "billing_enabled", True)
    monkeypatch.setattr(settings, "polar_webhook_secret", SECRET)
    monkeypatch.setattr(settings, "polar_products", {"registry": PRODUCT})
    fake = FakePolar()
    async with PolarAsync("polar_oat_test", base_url=fake.url, event_queue=None) as client:
        app.state.polar = client
        yield fake
    fake.close()


async def person(client, auth, session_factory, handle: str) -> dict[str, str]:
    headers = await onboard(client, auth, handle)
    async with session_factory() as session:
        await session.execute(update(User).where(User.handle == handle).values(email=f"{handle}@example.com"))
        await session.commit()
    return headers


@pytest.fixture
async def alice(client, auth, session_factory):
    return await person(client, auth, session_factory, "alice")


async def me(client, headers) -> str:
    return (await client.get("/api/me", headers=headers)).json()["id"]


async def billing(client, headers) -> dict:
    return (await client.get("/api/me/billing", headers=headers)).json()


def code(response) -> tuple[int, str]:
    return response.status_code, response.json()["detail"]["code"]


async def hook(client, sent) -> dict:
    response = await client.post("/hooks/polar", content=sent[0], headers=sent[1])
    assert response.status_code == 202, response.text
    return response.json()


async def test_with_billing_off_nothing_is_offered_and_nobody_is_asked(client, alice):
    body = await billing(client, alice)
    assert (body["enabled"], body["subscription"], body["offers"]) == (False, None, [])
    for path, sent in (("checkout", {"plan": "registry"}), ("portal", {}), ("cancel", None), ("refresh", None)):
        assert code(await client.post(f"/api/me/billing/{path}", json=sent, headers=alice)) == (409, "billing_off")
    assert (await client.post("/hooks/polar", content=b"{}")).status_code == 409


def test_real_money_moves_in_production_and_nowhere_else(monkeypatch):
    ready = {"billing_enabled": True, "polar_access_token": "t", "polar_webhook_secret": "s"}
    for env, server, starts in (
        ("production", "production", True),
        ("production", "sandbox", False),  # a test card would buy a plan
        ("staging", "sandbox", True),
        ("staging", "production", False),
        ("development", "production", False),
    ):
        config = Settings(_env_file=None, env=env, polar_server=server, **ready)
        if not starts:
            with pytest.raises(RuntimeError, match="EMPIREO_POLAR_SERVER"):
                enforce_billing(config)
            continue
        enforce_billing(config)
        monkeypatch.setattr(subscriptions, "PolarAsync", lambda *_, environment, **__: environment)
        assert polar_from_settings(config) == server


def test_only_a_complete_polar_starts(monkeypatch):
    ready = {"billing_enabled": True, "polar_access_token": "t", "polar_webhook_secret": "s"}
    config = Settings(_env_file=None, **ready)
    enforce_billing(config)
    assert polar_from_settings(config) is not None
    assert polar_from_settings(Settings(_env_file=None, polar_access_token="t")) is None
    enforce_billing(Settings(_env_file=None, polar_server="production"))
    for wrong in (
        {"polar_server": "production"},
        {"polar_access_token": None},
        {"polar_access_token": " "},
        {"polar_webhook_secret": ""},
        {"polar_products": {"registry": ""}},
        {"polar_products": {"registry": "same", "runtime": "same"}},
        {"polar_yearly_products": {"registry": "p2"}},
        {"polar_products": {"registry": "same"}, "polar_yearly_products": {"registry": "same"}},
        {"polar_products": {"registry": "p1"}, "polar_yearly_products": {"registry": " "}},
    ):
        with pytest.raises(RuntimeError):
            enforce_billing(Settings(_env_file=None, **{**ready, **wrong}))
    # two plans on sale, one product
    monkeypatch.setitem(PLANS, "runtime", PLANS["runtime"].model_copy(update={"available": True}))
    with pytest.raises(RuntimeError, match="product of its own"):
        enforce_billing(
            Settings(_env_file=None, **{**ready, "polar_products": {"registry": "same", "runtime": "same"}})
        )


async def test_a_plan_paid_by_the_year(client, alice, polar, monkeypatch):
    user, url, wanted = await me(client, alice), "/api/me/billing", {"plan": "registry", "every": "year"}
    assert (await billing(client, alice))["yearly"] == []
    assert code(await client.post(f"{url}/checkout", json=wanted, headers=alice)) == (422, "unknown_plan")

    monkeypatch.setattr(settings, "polar_yearly_products", {"registry": YEARLY})
    assert (await billing(client, alice))["yearly"] == ["registry"]
    assert (await client.post(f"{url}/checkout", json=wanted, headers=alice)).status_code == 200
    assert polar.asked[-1][2]["products"] == [YEARLY]

    polar.pay(user, product_id=YEARLY, recurring_interval="year")
    assert (await client.post(f"{url}/refresh", headers=alice)).json()["plan"] == "registry"
    assert (await billing(client, alice))["plan"] == "registry"
    # moved to the month, at Polar's portal
    polar.subscriptions[user]["product_id"] = PRODUCT
    assert (await client.post(f"{url}/refresh", headers=alice)).json()["plan"] == "registry"


async def test_subscribe_cancel_and_resume(client, alice, polar):
    user = await me(client, alice)
    url = "/api/me/billing"
    assert (await billing(client, alice))["offers"] == ["registry"]
    assert code(await client.post(f"{url}/checkout", json={"plan": "gold"}, headers=alice)) == (422, "unknown_plan")
    assert code(await client.post(f"{url}/portal", json={}, headers=alice)) == (409, "not_subscribed")
    assert code(await client.post(f"{url}/cancel", headers=alice)) == (409, "not_subscribed")
    assert (await client.post(f"{url}/refresh", headers=alice)).json() is None

    go = await client.post(f"{url}/checkout", json={"plan": "registry", "locale": "es"}, headers=alice)
    assert go.json()["url"].startswith(polar.url)
    sent = polar.asked[-1][2]
    assert (sent["products"], sent["external_customer_id"]) == ([PRODUCT], user)
    assert sent["success_url"] == "http://localhost:3000/es/settings/billing?paid=1"
    # the customer was there before the checkout, so what is paid is this account's whatever address is typed
    assert polar.customers == {user: "alice@example.com"}

    assert polar.checkout(user, "alice@example.com") == user
    assert (await client.post(f"{url}/refresh", headers=alice)).json()["status"] == "active"
    body = await billing(client, alice)
    assert (body["plan"], body["source"], body["subscription"]["over"]) == ("registry", "polar", False)
    again = await client.post(f"{url}/checkout", json={"plan": "registry"}, headers=alice)
    assert code(again) == (409, "already_subscribed")
    assert (await client.post(f"{url}/portal", json={}, headers=alice)).json()["url"] == f"{polar.url}/portal"

    assert (await client.post(f"{url}/cancel", headers=alice)).json()["cancel_at_period_end"] is True
    body = await billing(client, alice)
    # paid until the end of the period, so the plan stays
    assert body["plan"] == "registry" and body["subscription"]["cancel_at_period_end"] is True
    assert (await client.post(f"{url}/resume", headers=alice)).json()["cancel_at_period_end"] is False

    polar.down = True
    assert code(await client.post(f"{url}/cancel", headers=alice)) == (502, "billing_unavailable")
    assert (await billing(client, alice))["subscription"]["cancel_at_period_end"] is False


async def test_the_webhook_is_signed_applied_once_and_in_order(client, alice, polar):
    user = await me(client, alice)
    polar.pay(user)
    other = "whsec_" + base64.b64encode(b"another").decode()
    forged = polar.event(user, id="evt_0", secret=other)
    refused = await client.post("/hooks/polar", content=forged[0], headers=forged[1])
    assert code(refused) == (403, "bad_signature")
    assert (await billing(client, alice))["plan"] == "free"

    now = datetime.now(UTC)
    first = polar.event(user, id="evt_1", at=now)
    assert await hook(client, first) == {"applied": True}
    assert (await billing(client, alice))["plan"] == "registry"

    polar.subscriptions[user]["cancel_at_period_end"] = True
    assert await hook(client, polar.event(user, id="evt_2", at=now + timedelta(seconds=5))) == {"applied": True}
    # the first again, and one that Polar sent earlier and arrives late
    assert await hook(client, first) == {"applied": False}
    polar.subscriptions[user]["cancel_at_period_end"] = False
    await hook(client, polar.event(user, id="evt_3", at=now - timedelta(seconds=5)))
    assert (await billing(client, alice))["subscription"]["cancel_at_period_end"] is True

    # a stranger, and an event that has nothing to say here
    assert await hook(client, polar.event("nobody", id="evt_4")) == {"applied": False}


async def test_a_failed_payment_takes_the_plan_and_the_end_opens_the_offer_again(client, alice, polar):
    user = await me(client, alice)
    polar.pay(user)
    await hook(client, polar.event(user, id="evt_1"))
    polar.subscriptions[user]["status"] = "past_due"
    late = polar.event(user, id="evt_2")
    polar.down = True
    assert (await client.post("/hooks/polar", content=late[0], headers=late[1])).status_code == 502
    polar.down = False
    # the failed attempt did not use up its id
    assert await hook(client, late) == {"applied": True}
    body = await billing(client, alice)
    assert (body["plan"], body["subscription"]["status"], body["subscription"]["over"]) == ("free", "past_due", False)

    polar.subscriptions[user]["status"] = "canceled"
    await hook(client, polar.event(user, id="evt_3"))
    assert (await billing(client, alice))["subscription"]["over"] is True
    assert (await client.post("/api/me/billing/checkout", json={"plan": "registry"}, headers=alice)).status_code == 200


async def test_a_plan_given_by_hand_stays(client, alice, polar, session_factory):
    user = await me(client, alice)
    async with session_factory() as session:
        session.add(Entitlement(user_id=UUID(user), plan="team", source="manual", capabilities={}))
        await session.commit()
    polar.pay(user)
    await hook(client, polar.event(user, id="evt_1"))
    polar.subscriptions[user]["status"] = "canceled"
    await hook(client, polar.event(user, id="evt_2"))
    body = await billing(client, alice)
    assert body["plan"] == "team" and body["offers"] == []
    refused = await client.post("/api/me/billing/checkout", json={"plan": "registry"}, headers=alice)
    assert code(refused) == (409, "plan_given")


async def test_an_account_that_would_go_on_paying_is_not_closed(client, alice, auth, polar):
    user = await me(client, alice)
    polar.pay(user)
    await hook(client, polar.event(user, id="evt_1"))
    sub = (await client.get("/api/me", headers=alice)).json()["clerk_user_id"]
    fresh = auth(sub, fva=[0, -1])
    assert code(await client.request("DELETE", "/api/me", json={"handle": "alice"}, headers=fresh)) == (
        409,
        "subscription_active",
    )
    await client.post("/api/me/billing/cancel", headers=alice)
    assert (await client.request("DELETE", "/api/me", json={"handle": "alice"}, headers=fresh)).status_code == 204


async def test_the_api_does_not_start_with_the_wrong_server(monkeypatch):
    monkeypatch.setattr(settings, "billing_enabled", True)
    monkeypatch.setattr(settings, "polar_server", "production")
    with pytest.raises(RuntimeError, match="EMPIREO_POLAR_SERVER"):
        async with lifespan(real_app):
            pass


async def close(client, auth, headers, handle: str = "alice"):
    sub = (await client.get("/api/me", headers=headers)).json()["clerk_user_id"]
    return await client.request("DELETE", "/api/me", json={"handle": handle}, headers=auth(sub, fva=[0, -1]))


async def test_an_account_is_not_closed_over_a_payment_nobody_told_us_of(client, alice, auth, polar):
    user = await me(client, alice)
    polar.customers[user] = "alice@example.com"
    polar.pay(user)
    polar.down = True
    assert code(await close(client, auth, alice)) == (502, "billing_unavailable")
    polar.down = False
    assert code(await close(client, auth, alice)) == (409, "subscription_active")
    # and now it shows, so that it can be cancelled
    assert (await billing(client, alice))["subscription"]["charging"] is True


async def test_a_closed_account_leaves_no_customer_at_polar(client, alice, auth, app, polar, session_factory):
    user = await me(client, alice)
    await client.post("/api/me/billing/checkout", json={"plan": "registry"}, headers=alice)
    async with session_factory() as session:
        # closed at Clerk, by a way that asks nobody, with the checkout still open; then it is paid
        await close_account(session, await session.get(User, UUID(user)))
    assert polar.checkout(user, "alice@example.com") == user
    assert await hook(client, polar.event(user, id="evt_1")) == {"applied": False}
    async with session_factory() as session:
        polar.down = True
        assert await settle_customers(session, app.state.polar) == 0
        polar.down = False
        assert await settle_customers(session, app.state.polar) == 1
        assert (await session.scalars(select(ClosedAccount.polar_customer))).all() == [None]
        assert await settle_customers(session, app.state.polar) == 0
    assert polar.customers == {} and polar.subscriptions == {}


async def test_an_address_another_customer_has_is_refused_before_paying(client, alice, polar):
    polar.customers["somebody-else"] = "alice@example.com"
    refused = await client.post("/api/me/billing/checkout", json={"plan": "registry"}, headers=alice)
    assert code(refused) == (409, "email_in_use")
    assert not [path for _, path, _ in polar.asked if "checkouts" in path]


async def test_a_payment_already_made_opens_no_second_checkout(client, alice, polar):
    user = await me(client, alice)
    polar.pay(user)
    again = await client.post("/api/me/billing/checkout", json={"plan": "registry"}, headers=alice)
    assert code(again) == (409, "already_subscribed")


async def test_what_was_cancelled_at_polar_is_cancelled_here_too(client, alice, polar):
    user = await me(client, alice)
    polar.pay(user)
    await hook(client, polar.event(user, id="evt_1"))
    polar.subscriptions[user].update(cancel_at_period_end=True, modified_at=datetime.now(UTC).isoformat())
    cancelled = await client.post("/api/me/billing/cancel", headers=alice)
    assert cancelled.status_code == 200 and cancelled.json()["cancel_at_period_end"] is True


async def test_a_failed_payment_can_be_cancelled(client, alice, auth, polar):
    user = await me(client, alice)
    polar.pay(user)
    await hook(client, polar.event(user, id="evt_1"))
    polar.subscriptions[user]["status"] = "past_due"
    await hook(client, polar.event(user, id="evt_2"))
    assert code(await close(client, auth, alice)) == (409, "subscription_active")
    assert (await client.post("/api/me/billing/cancel", headers=alice)).status_code == 200
    assert (await close(client, auth, alice)).status_code == 204


async def test_a_slow_refresh_does_not_undo_what_came_after(client, alice, polar, app, monkeypatch):
    user = await me(client, alice)
    polar.pay(user, cancel_at_period_end=True)
    await hook(client, polar.event(user, id="evt_1"))
    ask = app.state.polar.customers.get_state_external

    async def slow(external_id, **kw):
        old = await ask(external_id, **kw)
        assert (await client.post("/api/me/billing/resume", headers=alice)).status_code == 200
        return old

    monkeypatch.setattr(app.state.polar.customers, "get_state_external", slow)
    assert (await client.post("/api/me/billing/refresh", headers=alice)).json()["cancel_at_period_end"] is False


async def test_a_customer_deleted_at_polar_has_no_plan(client, alice, polar):
    user = await me(client, alice)
    polar.pay(user)
    await hook(client, polar.event(user, id="evt_1"))
    polar.subscriptions.clear()
    assert (await client.post("/api/me/billing/refresh", headers=alice)).json()["over"] is True
    assert (await billing(client, alice))["plan"] == "free"


async def test_with_billing_switched_off_it_says_it_cannot_cancel(client, alice, auth, app, polar, monkeypatch):
    user = await me(client, alice)
    polar.pay(user)
    await hook(client, polar.event(user, id="evt_1"))
    monkeypatch.setattr(app.state, "polar", None)
    monkeypatch.setattr(settings, "billing_enabled", False)
    body = await billing(client, alice)
    assert body["enabled"] is False and body["subscription"]["charging"] is True
    assert code(await close(client, auth, alice)) == (409, "subscription_held")


async def test_a_subscription_that_ended_is_not_resumed(client, alice, polar):
    user = await me(client, alice)
    polar.pay(user, cancel_at_period_end=True)
    await hook(client, polar.event(user, id="evt_1"))
    polar.subscriptions[user].update(
        status="canceled", cancel_at_period_end=False, modified_at=datetime.now(UTC).isoformat()
    )
    assert code(await client.post("/api/me/billing/resume", headers=alice)) == (409, "not_subscribed")
    assert (await billing(client, alice))["subscription"]["over"] is True


async def test_an_unknown_product_gives_no_plan_and_can_be_cancelled(client, alice, auth, polar):
    user = await me(client, alice)
    polar.pay(user, product_id="another")
    await hook(client, polar.event(user, id="evt_1"))
    body = await billing(client, alice)
    assert body["plan"] == "free" and body["subscription"]["charging"] is True
    assert code(await close(client, auth, alice)) == (409, "subscription_active")
    assert (await client.post("/api/me/billing/cancel", headers=alice)).status_code == 200
    assert (await close(client, auth, alice)).status_code == 204


async def test_a_plan_taken_off_the_offer_stays_with_whoever_has_it(client, alice, polar, monkeypatch):
    user = await me(client, alice)
    polar.pay(user)
    await hook(client, polar.event(user, id="evt_1"))
    monkeypatch.setattr(settings, "polar_products", {"team": "another"})
    await hook(client, polar.event(user, id="evt_2"))
    assert (await billing(client, alice))["plan"] == "registry"
