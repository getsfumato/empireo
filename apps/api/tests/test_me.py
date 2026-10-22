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
