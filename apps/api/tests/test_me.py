from __future__ import annotations

from empireo_api.auth.clerk import ClerkProfile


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
    for stale in ({"fva": [11, -1]}, {"fva": [-1, -1]}, {}):
        r = await close("closing", **stale)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "reverification_required"
    assert unique_sub not in app.state.clerk_users.deleted
    assert (await close("closing", **fresh)).status_code == 204
    assert unique_sub in app.state.clerk_users.deleted
    assert (await client.get("/api/me", headers=headers())).status_code == 401
    assert (await client.get("/api/projects/closing/p")).status_code == 404


async def test_closing_changes_nothing_when_clerk_does_not_answer(client, app, signer, unique_sub, monkeypatch):
    import httpx

    async def down(_):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(app.state.clerk_users, "delete", down)
    h = {"Authorization": f"Bearer {signer.token(sub=unique_sub, fva=[0, -1])}"}
    r = await client.request("DELETE", "/api/me", json={"handle": None}, headers=h)
    assert r.status_code == 502 and r.json()["detail"]["code"] == "identity_unavailable"
    assert (await client.get("/api/me", headers=h)).status_code == 200
