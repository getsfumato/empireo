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


async def test_user_created_updated_deleted(client, auth, unique_sub):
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
    assert (await client.get("/api/me", headers=auth(unique_sub))).json()["email"] is None
