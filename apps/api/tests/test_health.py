"""Readiness lists Postgres and the signing key. Liveness stays a cheap 200."""

from __future__ import annotations

from empireo_api.db import session as db_session
from empireo_api.main import create_app
from httpx import ASGITransport, AsyncClient


async def test_ready_ok(client):
    response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"postgres": "ok", "signing_key": "ok"}}
    assert (await client.get("/health/live")).json() == {"status": "ok"}


class _Down:
    def connect(self):
        raise ConnectionError("refused")


async def test_ready_postgres_down(client, monkeypatch):
    monkeypatch.setattr(db_session, "engine", _Down())
    response = await client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body == {"status": "fail", "checks": {"postgres": "fail", "signing_key": "ok"}}
    assert "postgresql" not in response.text
    assert (await client.get("/health/live")).status_code == 200


async def test_ready_signing_key_missing(client, app):
    app.state.token_signing_key = None
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "fail", "checks": {"postgres": "ok", "signing_key": "fail"}}


async def test_ready_signing_key_unusable(client, app):
    class Broken:
        def jwks(self):
            raise ValueError("not a key")

    app.state.token_signing_key = Broken()
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["signing_key"] == "fail"
    assert "not a key" not in response.text


async def test_ready_does_not_require_the_shared_client(monkeypatch):
    """A process with no signing key still answers, and the body names the failed check."""
    app = create_app()
    app.state.token_signing_key = None

    monkeypatch.setattr(db_session, "engine", _Down())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"] == {"postgres": "fail", "signing_key": "fail"}
