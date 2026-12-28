from __future__ import annotations

import asyncio
from datetime import timedelta

import httpx
import pytest
from empireo_api.auth.clerk import ClerkProfile
from empireo_api.users import service


async def test_me_requires_session(client):
    r = await client.get("/api/me")
    assert r.status_code == 401


async def test_me_creates_user_from_backend_api(client, app, auth, unique_sub):
    app.state.clerk_users.profiles[unique_sub] = ClerkProfile(
        clerk_user_id=unique_sub,
        username="alex",
        email="alex@example.org",
        display_name="Alex",
        avatar_url=None,
        github_login="alexfiorenza",
    )
    r = await client.get("/api/me", headers=auth(unique_sub))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["clerk_user_id"] == unique_sub
    assert body["email"] == "alex@example.org"
    assert body["github_login"] == "alexfiorenza"
    assert body["handle"] is None and body["onboarded"] is False
    calls = app.state.clerk_users.calls
    r2 = await client.get("/api/me", headers=auth(unique_sub))
    assert r2.json()["id"] == body["id"]
    assert app.state.clerk_users.calls == calls


async def test_a_first_visit_that_asks_twice_at_once(client, app, auth, unique_sub, monkeypatch):
    # nobody writes the row until all have looked for it
    looked, ask = asyncio.Barrier(5), app.state.clerk_users.get

    async def together(sub):
        await asyncio.wait_for(looked.wait(), 10)
        return await ask(sub)

    monkeypatch.setattr(app.state.clerk_users, "get", together)
    asked = await asyncio.gather(*(client.get("/api/me", headers=auth(unique_sub)) for _ in range(5)))
    assert {r.status_code for r in asked} == {200}
    assert len({r.json()["id"] for r in asked}) == 1


async def test_me_via_session_cookie(client, signer, unique_sub):
    client.cookies.set("__session", signer.token(sub=unique_sub))
    r = await client.get("/api/me")
    client.cookies.clear()
    assert r.status_code == 200


async def test_onboarding_sets_handle_once(client, auth, unique_sub):
    h = auth(unique_sub)
    assert (await client.post("/api/me/onboarding", json={"handle": "Alex"}, headers=h)).status_code == 422
    assert (await client.post("/api/me/onboarding", json={"handle": "api"}, headers=h)).status_code == 422
    r = await client.post("/api/me/onboarding", json={"handle": "alex-f"}, headers=h)
    assert r.status_code == 200 and r.json()["handle"] == "alex-f" and r.json()["onboarded"] is True
    assert (await client.post("/api/me/onboarding", json={"handle": "other"}, headers=h)).status_code == 409


async def test_handle_must_be_unique(client, auth, unique_sub):
    other = unique_sub + "b"
    assert (
        await client.post("/api/me/onboarding", json={"handle": "shared"}, headers=auth(unique_sub))
    ).status_code == 200
    assert (await client.post("/api/me/onboarding", json={"handle": "shared"}, headers=auth(other))).status_code == 409


async def test_refresh_copies_the_profile_from_clerk(client, app, auth, unique_sub):
    h = auth(unique_sub)
    assert (await client.get("/api/me", headers=h)).json()["avatar_url"] is None
    app.state.clerk_users.profiles[unique_sub] = ClerkProfile(unique_sub, None, None, "Ana", "https://img/x", None)
    assert (await client.get("/api/me", headers=h)).json()["display_name"] is None
    body = (await client.post("/api/me/refresh", headers=h)).json()
    assert body["display_name"] == "Ana" and body["avatar_url"] == "https://img/x"


def test_a_drawing_clerk_made_up_is_not_a_photo():
    data = {"id": "u", "image_url": "https://img/x", "has_image": False}
    assert ClerkProfile.from_clerk_user(data).avatar_url is None
    assert ClerkProfile.from_clerk_user({**data, "has_image": True}).avatar_url == "https://img/x"


async def test_closing_an_account(client, app, signer, unique_sub):
    def headers(**claims):
        return {"Authorization": f"Bearer {signer.token(sub=unique_sub, **claims)}"}

    async def close(handle, **claims):
        return await client.request("DELETE", "/api/me", json={"handle": handle}, headers=headers(**claims))

    fresh = {"fva": [0, -1]}
    await client.post("/api/me/onboarding", json={"handle": "closing"}, headers=headers())
    assert (await client.post("/api/projects", json={"slug": "p", "name": "P"}, headers=headers())).status_code == 201
    assert (await close("other", **fresh)).json()["detail"]["code"] == "handle_mismatch"
    # an old sign-in, or a token that does not say, is not enough
    for stale in ({"fva": [11, -1]}, {"fva": [-1, -1]}, {"fva": [0, 11]}, {}):
        r = await close("closing", **stale)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "reverification_required"
    assert unique_sub not in app.state.clerk_users.deleted
    assert (await close("closing", **fresh)).status_code == 204
    assert unique_sub in app.state.clerk_users.deleted
    assert (await client.get("/api/me", headers=headers())).status_code == 401
    assert (await client.get("/api/projects/closing/p")).status_code == 404


@pytest.mark.parametrize("deleted_at_clerk", [True, False])
@pytest.mark.parametrize("answer", [None, 503])
async def test_a_closing_cut_short_is_settled_later(
    client, app, signer, unique_sub, monkeypatch, session_factory, deleted_at_clerk, answer
):
    clerk = app.state.clerk_users

    async def lost(clerk_user_id):
        if deleted_at_clerk:
            clerk.deleted.add(clerk_user_id)
        if answer:
            request = httpx.Request("DELETE", "https://clerk")
            raise httpx.HTTPStatusError("failed", request=request, response=httpx.Response(answer))
        raise httpx.ReadTimeout("no answer")

    monkeypatch.setattr(clerk, "delete", lost)
    h = {"Authorization": f"Bearer {signer.token(sub=unique_sub, fva=[0, -1])}"}
    r = await client.request("DELETE", "/api/me", json={"handle": None}, headers=h)
    assert r.status_code == 502 and r.json()["detail"]["code"] == "closing_unsettled"
    async with session_factory() as session:
        assert await service.settle_closings(session, clerk) == 0  # it may still be finishing by itself
        monkeypatch.setattr(service, "SETTLE_AFTER", timedelta(0))
        assert await service.settle_closings(session, clerk) == 1
        assert await service.settle_closings(session, clerk) == 0
    assert (await client.get("/api/me", headers=h)).status_code == (401 if deleted_at_clerk else 200)


async def test_a_closing_clerk_refuses_changes_nothing(client, app, signer, unique_sub, monkeypatch, session_factory):
    async def refuse(_):
        raise httpx.HTTPStatusError(
            "no", request=httpx.Request("DELETE", "https://clerk"), response=httpx.Response(422)
        )

    monkeypatch.setattr(app.state.clerk_users, "delete", refuse)
    monkeypatch.setattr(service, "SETTLE_AFTER", timedelta(0))
    h = {"Authorization": f"Bearer {signer.token(sub=unique_sub, fva=[0, -1])}"}
    r = await client.request("DELETE", "/api/me", json={"handle": None}, headers=h)
    assert r.status_code == 502 and r.json()["detail"]["code"] == "identity_unavailable"
    async with session_factory() as session:
        assert await service.settle_closings(session, app.state.clerk_users) == 0
    assert (await client.get("/api/me", headers=h)).status_code == 200


async def test_a_refusal_does_not_lift_the_mark_of_a_lost_closing(
    client, app, signer, unique_sub, monkeypatch, session_factory
):
    clerk = app.state.clerk_users
    answers = [httpx.ReadTimeout("no answer")]

    async def answer(clerk_user_id):
        clerk.deleted.add(clerk_user_id)
        if answers:
            raise answers.pop()
        request = httpx.Request("DELETE", "https://clerk")
        raise httpx.HTTPStatusError("slow down", request=request, response=httpx.Response(429))

    monkeypatch.setattr(clerk, "delete", answer)
    monkeypatch.setattr(service, "SETTLE_AFTER", timedelta(0))
    h = {"Authorization": f"Bearer {signer.token(sub=unique_sub, fva=[0, -1])}"}
    for _ in range(2):
        r = await client.request("DELETE", "/api/me", json={"handle": None}, headers=h)
        assert r.json()["detail"]["code"] == "closing_unsettled"
    async with session_factory() as session:
        assert await service.settle_closings(session, clerk) == 1
    assert (await client.get("/api/me", headers=h)).status_code == 401
