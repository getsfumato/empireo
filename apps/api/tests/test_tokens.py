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
