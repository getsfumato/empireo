"""Test rig: a real Postgres (the compose one, database `empireo_test`), a local RSA key standing in for Clerk's,
and a stub for the two things that would call out (Clerk's Backend API, GitHub's .keys)."""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

# before anything imports the settings: without it the API takes itself for a deployment
os.environ["EMPIREO_ENV"] = "development"

import asyncpg
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from empireo_api.auth.clerk import ClerkProfile, ClerkVerifier
from empireo_api.db import Base, get_session, make_engine
from empireo_api.main import create_app
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import settings
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

# nor may a developer's own .env switch billing on here, or lend its token
settings.billing_enabled, settings.polar_access_token, settings.polar_webhook_secret = False, None, None
settings.polar_products, settings.polar_yearly_products, settings.polar_retired_products = {}, {}, {}
settings.polar_storage_meter = None

TEST_URL = os.environ.get(
    "EMPIREO_TEST_DATABASE_URL", "postgresql+asyncpg://empireo:empireo@localhost:5432/empireo_test"
)
ISSUER = "https://empireo-test.clerk.accounts.dev"
PARTY = "http://localhost:3000"


async def _ensure_database(url: str) -> None:
    plain = url.replace("postgresql+asyncpg://", "postgresql://")
    base, _, name = plain.rpartition("/")
    conn = await asyncpg.connect(base + "/postgres")
    try:
        exists = await conn.fetchval("select 1 from pg_database where datname = $1", name)
        if not exists:
            await conn.execute(f'create database "{name}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
async def engine():
    await _ensure_database(TEST_URL)
    engine = make_engine(TEST_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session_factory(engine):
    async with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(text(f'truncate table "{table.name}" cascade'))
    return async_sessionmaker(engine, expire_on_commit=False)


@dataclass
class Signer:
    private_pem: bytes
    kid: str
    jwks: dict

    def token(self, sub: str = "user_test1", azp: str | None = PARTY, ttl: int = 60, **extra) -> str:
        now = int(time.time())
        payload = {"sub": sub, "sid": "sess_1", "iss": ISSUER, "iat": now, "nbf": now - 5, "exp": now + ttl, "v": 2}
        if azp:
            payload["azp"] = azp
        payload.update(extra)
        return jwt.encode(payload, self.private_pem, algorithm="RS256", headers={"kid": self.kid})


@pytest.fixture(scope="session")
def signer() -> Signer:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    public.update({"kid": "kid-test", "use": "sig", "alg": "RS256"})
    return Signer(private_pem=pem, kid="kid-test", jwks={"keys": [public]})


class FakeClerkUsers:
    def __init__(self) -> None:
        self.profiles: dict[str, ClerkProfile] = {}
        self.deleted: set[str] = set()
        self.calls = 0

    async def get(self, clerk_user_id: str) -> ClerkProfile | None:
        self.calls += 1
        if clerk_user_id in self.deleted:
            return None
        return self.profiles.get(clerk_user_id) or ClerkProfile(clerk_user_id, None, None, None, None, None)

    async def delete(self, clerk_user_id: str) -> None:
        self.deleted.add(clerk_user_id)


@pytest.fixture
async def app(session_factory, signer):
    app = create_app()
    verifier = ClerkVerifier(ISSUER, f"{ISSUER}/.well-known/jwks.json", [PARTY])
    verifier.load_jwks(signer.jwks)
    app.state.clerk_verifier = verifier
    app.state.clerk_users = FakeClerkUsers()
    app.state.token_signing_key = SigningKey.generate("empireo-dev")
    app.state.reindex_calls = []

    async def fake_reindex(repository, tags, key):
        app.state.reindex_calls.append((repository, tags))

    app.state.reindex = fake_reindex
    app.state.measure_calls = []

    async def fake_measure(repository):
        app.state.measure_calls.append(repository)

    app.state.measure = fake_measure
    app.state.github_keys = {}

    async def fetch_github(login: str) -> str:
        return app.state.github_keys[login]

    app.state.github_keys_fetcher = fetch_github

    async def override_session() -> AsyncIterator:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    from empireo_api.locks import redis_client, reset_client

    reset_client()
    try:
        redis = await redis_client()
        async for key in redis.scan_iter(match="empireo:index:*"):
            await redis.delete(key)
    except Exception:
        pass
    return app


@pytest.fixture(autouse=True)
def reset_metrics():
    from empireo_api import metrics

    metrics.reset()
    yield
    metrics.reset()


@pytest.fixture(autouse=True)
def stub_external_registries(monkeypatch):
    """Keep credential probes and SSRF DNS off the public internet."""
    from empireo_api.registries.providers.ecr import reset_token_cache

    from tests.fake_registry import REGISTRY

    REGISTRY.reset()
    reset_token_cache()

    def resolve_sync(host: str, port: int) -> list[str]:
        if host in {"localhost", "localhost.localdomain"}:
            return ["127.0.0.1"]
        return ["1.1.1.1"]

    import empireo_api.registries.http as registry_http

    if not hasattr(registry_http, "_unpatched_request"):
        registry_http._unpatched_request = registry_http.request
    monkeypatch.setattr("empireo_api.registries.ssrf.resolve_host", REGISTRY.resolve)
    monkeypatch.setattr("empireo_api.registries.ssrf.resolve_host_sync", resolve_sync)
    monkeypatch.setattr("empireo_api.registries.http.request", REGISTRY.request)


@pytest.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.fixture
def auth(signer):
    def headers(sub: str = "user_test1", **kw) -> dict[str, str]:
        return {"Authorization": f"Bearer {signer.token(sub=sub, **kw)}"}

    return headers


@pytest.fixture
def unique_sub() -> str:
    return f"user_{uuid.uuid4().hex[:12]}"
