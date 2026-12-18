from __future__ import annotations

from empireo_api.tokens.service import MARKER, hash_token, mint, verify_basic


def test_mint_shape():
    m = mint()
    assert m.plain.startswith(MARKER) and len(m.prefix) == 8 and m.token_hash == hash_token(m.plain)
    assert mint().plain != m.plain


async def test_token_lifecycle(client, auth, unique_sub, session_factory):
    h = auth(unique_sub)
    assert (await client.post("/api/me/tokens", json={"name": "laptop"}, headers=h)).status_code == 409
    await client.post("/api/me/onboarding", json={"handle": "tokenuser"}, headers=h)
    assert (await client.post("/api/me/tokens", json={"name": "x", "scopes": ["admin"]}, headers=h)).status_code == 422
    r = await client.post("/api/me/tokens", json={"name": "laptop", "scopes": ["registry:read"]}, headers=h)
    assert r.status_code == 201, r.text
    minted = r.json()
    assert minted["token"].startswith(MARKER) and minted["live"] is True and minted["scopes"] == ["registry:read"]
    listed = (await client.get("/api/me/tokens", headers=h)).json()
    assert len(listed) == 1 and "token" not in listed[0] and listed[0]["prefix"] == minted["prefix"]

    async with session_factory() as session:
        ok = await verify_basic(session, "tokenuser", minted["token"])
        assert ok is not None and ok[0].handle == "tokenuser" and ok[1].last_used_at is not None
        assert await verify_basic(session, "someoneelse", minted["token"]) is None
        assert await verify_basic(session, "tokenuser", MARKER + "nope") is None
        assert await verify_basic(session, "tokenuser", "plainpassword") is None

    assert (await client.delete(f"/api/me/tokens/{minted['id']}", headers=h)).status_code == 204
    assert (await client.get("/api/me/tokens", headers=h)).json()[0]["live"] is False
    async with session_factory() as session:
        assert await verify_basic(session, "tokenuser", minted["token"]) is None


async def test_cli_exchange(client, auth, signer, monkeypatch, session_factory):
    import time

    import jwt
    from empireo_api.settings import settings

    from tests.conftest import ISSUER
    from tests.test_projects import onboard

    monkeypatch.setattr(settings, "clerk_issuer", ISSUER)
    monkeypatch.setattr(settings, "cli_client_id", "vitruvio-test")
    monkeypatch.setattr(settings, "cli_allow_missing_audience", False)
    web = await onboard(client, auth, "author")
    discovery = await client.get("/.well-known/empireo.json")
    assert discovery.json()["client_id"] == "vitruvio-test"
    assert "public" in discovery.headers["cache-control"]
    path = "/api/cli/tokens/exchange"
    body = {"hostname": "desktop"}
    assert (await client.post(path, json=body, headers=web)).status_code == 401

    def oauth(app_id, ttl=60, audience=settings.public_api_url):
        now = int(time.time())
        token = jwt.encode(
            {
                "iss": ISSUER,
                "iat": now,
                "exp": now + ttl,
                "sub": "user_author",
                "client_id": app_id,
                "scope": "profile",
                **({"aud": audience} if audience is not None else {}),
            },
            signer.private_pem,
            algorithm="RS256",
            headers={"kid": signer.kid, "typ": "at+jwt"},
        )
        return {"Authorization": "Bearer " + token}

    for bad in (oauth("other"), oauth("vitruvio-test", -300)):
        assert (await client.post(path, json=body, headers=bad)).status_code == 401
    assert (await client.get("/api/me/tokens", headers=oauth("vitruvio-test"))).status_code == 401
    public = oauth("vitruvio-test", audience=None)
    assert (await client.post(path, json=body, headers=public)).status_code == 401
    monkeypatch.setattr(settings, "cli_allow_missing_audience", True)
    for bad in (
        oauth("other", audience=None),
        oauth("vitruvio-test", audience="another"),
        oauth("vitruvio-test", audience=""),
    ):
        assert (await client.post(path, json=body, headers=bad)).status_code == 401
    result = await client.post(path, json=body, headers=public)
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    pat = result.json()["token"]
    cli = {"Authorization": "Bearer " + pat}
    assert (await client.get("/api/me/tokens", headers=cli)).status_code == 401
    listed = (await client.get("/api/me/tokens", headers=web)).json()[0]
    assert listed["client"] == "cli" and "desktop" in listed["name"]
    assert (await client.post("/api/projects", json={"slug": "biology"}, headers=cli)).status_code == 201
    assert (await client.get("/v2/token", auth=("author", pat))).status_code == 200
    second = await client.post(path, json={"hostname": "laptop"}, headers=public)
    other = second.json()["token"]
    assert (await client.delete("/api/cli/tokens/current", headers=cli)).status_code == 204
    assert (await client.get("/v2/token", auth=("author", pat))).status_code == 401
    assert (await client.post("/api/projects", json={"slug": "physics"}, headers=cli)).status_code == 401
    assert (await client.get("/v2/token", auth=("author", other))).status_code == 200
    other_cli = {"Authorization": "Bearer " + other}
    assert (await client.post("/api/projects", json={"slug": "physics"}, headers=other_cli)).status_code == 201

    # Expiry must invalidate both entry points without an explicit logout.
    from datetime import timedelta

    from empireo_api.db import PersonalAccessToken
    from empireo_api.db.base import utcnow
    from sqlalchemy import select

    async with session_factory() as session:
        device = await session.scalar(
            select(PersonalAccessToken).where(PersonalAccessToken.token_hash == hash_token(other))
        )
        assert device.client == "cli" and device.revoked_at is None
        assert abs(device.expires_at - device.created_at - timedelta(days=90)) < timedelta(seconds=5)
        device.expires_at = utcnow() - timedelta(seconds=1)
        await session.commit()
    assert (await client.get("/v2/token", auth=("author", other))).status_code == 401
    assert (await client.post("/api/projects", json={"slug": "expired"}, headers=other_cli)).status_code == 401
