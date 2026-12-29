from __future__ import annotations

import base64

import pytest
from empireo_api.db import Brain, Project, ProjectMember, User
from empireo_api.registry_token.keys import SigningKey, mint, verify
from empireo_api.registry_token.scopes import parse_scope, parse_scopes
from empireo_api.settings import settings
from sqlalchemy import select

SERVICE = "empireo-registry"


@pytest.mark.parametrize("scopes", [[], None, ["api:read"]])
async def test_unscoped_device_cannot_pull_private_content(world, session_factory, scopes):
    from empireo_api.db import PersonalAccessToken
    from empireo_api.registry_token.access import Account, grant

    async with session_factory() as session:
        owner = (await session.execute(select(User).where(User.handle == "alice"))).scalar_one()
        account = Account(owner, PersonalAccessToken(scopes=scopes))
        assert await grant(session, account, parse_scope("repository:alice/proj-priv:pull")) == []


def test_parse_scope():
    s = parse_scope("repository:alice/proj-pub:pull,push")
    assert s is not None and (s.type, s.name, s.actions) == ("repository", "alice/proj-pub", ("pull", "push"))
    assert parse_scope("registry:catalog:*").name == "catalog"
    assert parse_scope("garbage") is None and parse_scope("repository::pull") is None
    assert [s.name for s in parse_scopes(["repository:a/b:pull repository:c/d:push", "repository:e/f:pull"])] == [
        "a/b",
        "c/d",
        "e/f",
    ]


def test_mint_and_verify():
    key = SigningKey.generate("kid-1")
    access = [{"type": "repository", "name": "alice/proj-pub", "actions": ["pull"]}]
    minted = mint(key, issuer="empireo", audience=SERVICE, subject="alice", access=access, ttl_seconds=60)
    claims = verify(minted.token, key, issuer="empireo", audience=SERVICE)
    assert claims["sub"] == "alice" and claims["access"] == access and claims["aud"] == SERVICE
    assert key.jwks()["keys"][0]["kid"] == "kid-1"


def basic(username: str, password: str) -> dict[str, str]:
    return {"Authorization": "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()}


@pytest.fixture
async def world(client, app, auth, session_factory):
    """alice owns proj with a public and a private brain; bob reads proj; carol is nobody. Each has a PAT."""
    app.state.token_signing_key = SigningKey.generate("empireo-dev")
    pats: dict[str, str] = {}
    for name in ("alice", "bob", "carol"):
        h = auth(f"user_{name}")
        assert (await client.post("/api/me/onboarding", json={"handle": name}, headers=h)).status_code == 200
        r = await client.post(
            "/api/me/tokens", json={"name": "cli", "scopes": ["registry:read", "registry:write"]}, headers=h
        )
        pats[name] = r.json()["token"]
    r = await client.post(
        "/api/me/tokens", json={"name": "ro", "scopes": ["registry:read"]}, headers=auth("user_alice")
    )
    pats["alice-ro"] = r.json()["token"]
    async with session_factory() as session:
        users = {u.handle: u for u in (await session.execute(select(User))).scalars()}
        project = Project(owner_user_id=users["alice"].id, slug="proj", name="Proj")
        session.add(project)
        await session.flush()
        session.add(ProjectMember(project_id=project.id, user_id=users["bob"].id, role="reader"))
        host = settings.registry_host
        session.add(Brain(project_id=project.id, slug="pub", visibility="public", repository=f"{host}/alice/proj-pub"))
        session.add(
            Brain(project_id=project.id, slug="priv", visibility="private", repository=f"{host}/alice/proj-priv")
        )
        await session.commit()
    return pats


async def token_access(client, scopes: list[str], headers: dict[str, str] | None = None):
    params = [("service", SERVICE)] + [("scope", s) for s in scopes]
    r = await client.get("/v2/token", params=params, headers=headers or {})
    return r


async def test_anonymous_pulls_public_only(client, world, app):
    r = await token_access(client, ["repository:alice/proj-pub:pull,push", "repository:alice/proj-priv:pull"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["token"] == body["access_token"] and body["expires_in"] == settings.token_ttl_seconds
    claims = verify(body["token"], app.state.token_signing_key, issuer=settings.token_issuer, audience=SERVICE)
    assert claims["sub"] == "" and claims["access"] == [
        {"type": "repository", "name": "alice/proj-pub", "actions": ["pull"]}
    ]


async def test_reader_pulls_private_but_cannot_push(client, world, app):
    r = await token_access(client, ["repository:alice/proj-priv:pull,push"], basic("bob", world["bob"]))
    claims = verify(r.json()["token"], app.state.token_signing_key, issuer=settings.token_issuer, audience=SERVICE)
    assert claims["sub"] == "bob" and claims["access"] == [
        {"type": "repository", "name": "alice/proj-priv", "actions": ["pull"]}
    ]


async def test_owner_pushes_with_a_write_token_only(client, world, app):
    r = await token_access(client, ["repository:alice/proj-priv:pull,push"], basic("alice", world["alice"]))
    claims = verify(r.json()["token"], app.state.token_signing_key, issuer=settings.token_issuer, audience=SERVICE)
    assert claims["access"][0]["actions"] == ["pull", "push"]
    r = await token_access(client, ["repository:alice/proj-priv:pull,push"], basic("alice", world["alice-ro"]))
    claims = verify(r.json()["token"], app.state.token_signing_key, issuer=settings.token_issuer, audience=SERVICE)
    assert claims["access"][0]["actions"] == ["pull"]


async def test_stranger_and_unknown_repository(client, world, app):
    r = await token_access(
        client, ["repository:alice/proj-priv:pull", "repository:alice/nope:pull,push"], basic("carol", world["carol"])
    )
    claims = verify(r.json()["token"], app.state.token_signing_key, issuer=settings.token_issuer, audience=SERVICE)
    assert claims["access"] == []


async def test_bad_credentials_and_service(client, world):
    r = await token_access(client, ["repository:alice/proj-pub:pull"], basic("alice", "empireo_pat_wrong"))
    assert r.status_code == 401 and "WWW-Authenticate" in r.headers
    r = await client.get("/v2/token", params={"service": "other"})
    assert r.status_code == 400


async def test_no_key_configured(client, app):
    app.state.token_signing_key = None
    r = await client.get("/v2/token", params={"service": SERVICE})
    assert r.status_code == 503


@pytest.mark.parametrize(
    ("age", "ttl", "issuer", "audience", "valid"),
    [
        (0, 60, "empireo", SERVICE, True),
        (60, 60, "empireo", SERVICE, False),
        (0, 300, "empireo", SERVICE, False),
        (0, 60, "other", SERVICE, False),
        (0, 60, "empireo", "other", False),
        (-90, 60, "empireo", SERVICE, False),
    ],
)
async def test_proxy_bearer(client, app, age, ttl, issuer, audience, valid):
    from datetime import UTC, datetime, timedelta

    key = app.state.token_signing_key = SigningKey.generate()
    token = mint(
        key,
        issuer=issuer,
        audience=audience,
        subject="reader",
        access=[],
        ttl_seconds=ttl,
        now=datetime.now(UTC) - timedelta(seconds=age),
    ).token
    for credential, expected in [(f"Bearer {token}", valid), ("Bearer invalid", False), ("", False)]:
        response = await client.get("/internal/oci/authorize", headers={"Authorization": credential})
        assert response.status_code == 204
        assert response.headers["Cache-Control"] == "no-store"
        assert (response.headers.get("X-OCI-Valid") == "yes") is expected


@pytest.mark.parametrize(
    ("subject", "ttl", "valid"),
    [("empireo/drafts", 3600, True), ("empireo/drafts", 3601, False), ("empireo/reader", 61, False), ("a", 61, False)],
)
async def test_only_a_draft_job_has_a_longer_bearer(client, app, subject, ttl, valid):
    key = app.state.token_signing_key = SigningKey.generate()
    identity = {"issuer": settings.token_issuer, "audience": SERVICE, "subject": subject}
    token = mint(key, **identity, access=[], ttl_seconds=ttl).token
    response = await client.get("/internal/oci/authorize", headers={"Authorization": f"Bearer {token}"})
    assert (response.headers.get("X-OCI-Valid") == "yes") is valid


def test_hosted_reader_renews_scoped_token_per_request():
    from empireo_api.brains.clients import hosted_access

    key = SigningKey.generate()
    auth = hosted_access("localhost:5050/test/project", key).client._registry.auth
    tokens = [auth.get_auth_header()["Authorization"].removeprefix("Bearer ") for _ in range(2)]
    assert tokens[0] != tokens[1]
    for token in tokens:
        claims = verify(token, key, issuer=settings.token_issuer, audience=SERVICE)
        assert claims["access"] == [{"type": "repository", "name": "test/project", "actions": ["pull"]}]
        assert claims["exp"] - claims["iat"] <= 60
