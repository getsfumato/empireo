from __future__ import annotations

import json
import time
from datetime import UTC, datetime

import pytest
from empireo_api.settings import settings
from svix.webhooks import Webhook

SECRET = "whsec_c2VjcmV0c2VjcmV0c2VjcmV0c2VjcmV0"


def signed(payload: dict) -> tuple[bytes, dict[str, str]]:
    body = json.dumps(payload)
    msg_id, ts = "msg_1", int(time.time())
    sig = Webhook(SECRET).sign(msg_id, datetime.fromtimestamp(ts, UTC), body)
    headers = {"svix-id": msg_id, "svix-timestamp": str(ts), "svix-signature": sig, "content-type": "application/json"}
    return body.encode(), headers


@pytest.fixture(autouse=True)
def webhook_secret(monkeypatch):
    monkeypatch.setattr(settings, "clerk_webhook_secret", SECRET)


async def test_rejects_bad_signature(client):
    body, headers = signed({"type": "user.created", "data": {"id": "user_w1"}})
    headers["svix-signature"] = "v1,AAAA"
    assert (await client.post("/hooks/clerk", content=body, headers=headers)).status_code == 400


async def test_user_created_updated_deleted(client, app, auth, unique_sub):
    data = {
        "id": unique_sub,
        "username": "hooked",
        "first_name": "Hook",
        "image_url": None,
        "primary_email_address_id": "e1",
        "email_addresses": [{"id": "e1", "email_address": "hook@example.org"}],
        "external_accounts": [{"provider": "oauth_github", "username": "hooked-gh"}],
    }
    body, headers = signed({"type": "user.created", "data": data})
    assert (await client.post("/hooks/clerk", content=body, headers=headers)).status_code == 204
    me = (await client.get("/api/me", headers=auth(unique_sub))).json()
    assert me["email"] == "hook@example.org" and me["github_login"] == "hooked-gh"

    data["email_addresses"][0]["email_address"] = "new@example.org"
    body, headers = signed({"type": "user.updated", "data": data})
    assert (await client.post("/hooks/clerk", content=body, headers=headers)).status_code == 204
    assert (await client.get("/api/me", headers=auth(unique_sub))).json()["email"] == "new@example.org"

    body, headers = signed({"type": "user.deleted", "data": {"id": unique_sub, "deleted": True}})
    assert (await client.post("/hooks/clerk", content=body, headers=headers)).status_code == 204
    # nor does an event that Clerk delivers late
    body, headers = signed({"type": "user.updated", "data": data})
    assert (await client.post("/hooks/clerk", content=body, headers=headers)).status_code == 204
    # a token that outlives the account does not bring it back
    app.state.clerk_users.deleted.add(unique_sub)
    assert (await client.get("/api/me", headers=auth(unique_sub))).status_code == 401


async def test_deleting_an_owner_keeps_their_usage_and_retires_the_handle(client, auth, unique_sub, session_factory):
    from uuid import UUID

    from empireo_api.db.models import UsageEvent
    from empireo_api.usage import record
    from sqlalchemy import select

    headers = auth(unique_sub)
    me = (await client.post("/api/me/onboarding", json={"handle": "leaving"}, headers=headers)).json()
    async with session_factory() as session:
        await record(session, UUID(me["id"]), "registry.egress", 5, "pull:leaving", {})
        await session.commit()
    body, signature = signed({"type": "user.deleted", "data": {"id": unique_sub, "deleted": True}})
    assert (await client.post("/hooks/clerk", content=body, headers=signature)).status_code == 204
    async with session_factory() as session:
        event = await session.scalar(select(UsageEvent).where(UsageEvent.external_id == "pull:leaving"))
        assert event.quantity == 5 and event.user_id is None
    r = await client.post("/api/me/onboarding", json={"handle": "leaving"}, headers=auth(unique_sub + "b"))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "handle_taken"
