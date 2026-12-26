from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from empireo_api.db.models import Entitlement
from empireo_api.settings import Settings, enforce_billing, settings
from empireo_api.users.subscriptions import polar_from_settings
from polar.v2026_10 import PolarAsync

from tests.fake_polar import PRODUCT, SECRET, FakePolar
from tests.test_projects import onboard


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


@pytest.fixture
async def alice(client, auth):
    return await onboard(client, auth, "alice")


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


def test_only_a_complete_sandbox_starts():
    ready = {"billing_enabled": True, "polar_access_token": "t", "polar_webhook_secret": "s"}
    config = Settings(_env_file=None, **ready)
    enforce_billing(config)
    assert polar_from_settings(config) is not None
    assert polar_from_settings(Settings(_env_file=None, polar_access_token="t")) is None
    enforce_billing(Settings(_env_file=None, polar_server="production"))
    for wrong in ({"polar_server": "production"}, {"polar_access_token": None}, {"polar_webhook_secret": ""}):
        with pytest.raises(RuntimeError):
            enforce_billing(Settings(_env_file=None, **{**ready, **wrong}))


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
    # who pays types their address at Polar: Empireo hands over none
    assert not {"customer_email", "customer_name"} & set(sent)

    polar.pay(user)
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
    assert (await billing(client, alice))["plan"] is None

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
    assert (body["plan"], body["subscription"]["status"], body["subscription"]["over"]) == (None, "past_due", False)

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
    assert (await billing(client, alice))["plan"] == "team"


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
