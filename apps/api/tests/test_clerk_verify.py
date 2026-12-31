from __future__ import annotations

import asyncio
import base64
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import jwt
import pytest
from empireo_api.auth import clerk as clerk_mod
from empireo_api.auth.clerk import AuthError, ClerkProfile, ClerkVerifier
from empireo_api.settings import issuer_from_publishable_key

from tests.conftest import ISSUER, PARTY


@pytest.fixture
def verifier(signer):
    v = ClerkVerifier(ISSUER, f"{ISSUER}/.well-known/jwks.json", [PARTY])
    v.load_jwks(signer.jwks)
    return v


async def test_valid_token(verifier, signer):
    claims = await verifier.verify(signer.token(sub="user_a"))
    assert claims.sub == "user_a"
    assert claims.azp == PARTY


async def test_expired_token(verifier, signer):
    with pytest.raises(AuthError) as exc:
        await verifier.verify(signer.token(ttl=-120))
    assert exc.value.code == "expired"


async def test_wrong_issuer(verifier, signer):
    with pytest.raises(AuthError) as exc:
        await verifier.verify(signer.token(iss="https://other.clerk.accounts.dev"))
    assert exc.value.code == "invalid"


async def test_unauthorized_party(verifier, signer):
    with pytest.raises(AuthError) as exc:
        await verifier.verify(signer.token(azp="https://evil.example"))
    assert exc.value.code == "azp"


async def test_missing_azp_is_allowed(verifier, signer):
    claims = await verifier.verify(signer.token(azp=None))
    assert claims.azp is None


async def test_unknown_kid_refetches_then_fails(signer):
    fetched = []

    class V(ClerkVerifier):
        async def fetch_jwks(self):
            fetched.append(1)
            other = dict(signer.jwks["keys"][0])
            other["kid"] = "kid-other"
            return {"keys": [other]}

    v = V(ISSUER, "https://x/jwks", [PARTY])
    with pytest.raises(AuthError) as exc:
        await v.verify(signer.token())
    assert exc.value.code == "unknown_key"
    assert fetched == [1]


def _token_with_kid(signer, kid: str) -> str:
    now = int(time.time())
    payload = {
        "sub": "user_test1",
        "sid": "sess_1",
        "iss": ISSUER,
        "iat": now,
        "nbf": now - 5,
        "exp": now + 60,
        "azp": PARTY,
        "v": 2,
    }
    return jwt.encode(payload, signer.private_pem, algorithm="RS256", headers={"kid": kid})


async def test_unknown_kids_do_not_refetch_within_min_interval(signer):
    fetched = []

    class V(ClerkVerifier):
        async def fetch_jwks(self):
            fetched.append(1)
            return signer.jwks

    v = V(ISSUER, "https://x/jwks", [PARTY])
    v.load_jwks(signer.jwks)
    for kid in ("kid-missing-1", "kid-missing-2", "kid-missing-3"):
        with pytest.raises(AuthError) as exc:
            await v.verify(_token_with_kid(signer, kid))
        assert exc.value.code == "unknown_key"
    assert fetched == []


async def test_concurrent_unknown_kids_share_one_refresh(signer):
    fetched = []
    started = asyncio.Event()
    release = asyncio.Event()

    class V(ClerkVerifier):
        async def fetch_jwks(self):
            fetched.append(1)
            started.set()
            await release.wait()
            return signer.jwks

    v = V(ISSUER, "https://x/jwks", [PARTY])
    first = asyncio.create_task(v.verify(_token_with_kid(signer, "kid-missing")))
    await started.wait()
    rest = [asyncio.create_task(v.verify(_token_with_kid(signer, f"kid-missing-{i}"))) for i in range(4)]
    await asyncio.sleep(0.05)
    release.set()
    results = await asyncio.gather(first, *rest, return_exceptions=True)
    assert all(isinstance(result, AuthError) and result.code == "unknown_key" for result in results)
    assert fetched == [1]


async def test_stale_refresh_failure_keeps_serving_cached_keys(signer):
    fetched = []

    class V(ClerkVerifier):
        async def fetch_jwks(self):
            fetched.append(1)
            raise httpx.ConnectError("clerk unavailable")

    v = V(ISSUER, "https://x/jwks", [PARTY], jwks_ttl=0, jwks_refresh_min_interval=0)
    v.load_jwks(signer.jwks)
    claims = await v.verify(signer.token(sub="user_cached"))
    assert claims.sub == "user_cached"
    assert fetched == [1]


async def test_rotated_key_is_accepted_after_min_interval(signer, monkeypatch):
    rotated_kid = "kid-rotated"
    rotated = dict(signer.jwks["keys"][0])
    rotated["kid"] = rotated_kid
    documents = [signer.jwks, {"keys": [rotated]}]
    fetched = []
    clock = {"now": 1_000.0}

    monkeypatch.setattr(clerk_mod.time, "monotonic", lambda: clock["now"])

    class V(ClerkVerifier):
        async def fetch_jwks(self):
            fetched.append(1)
            return documents[min(len(fetched) - 1, 1)]

    v = V(ISSUER, "https://x/jwks", [PARTY])
    await v.verify(signer.token())
    with pytest.raises(AuthError) as exc:
        await v.verify(_token_with_kid(signer, rotated_kid))
    assert exc.value.code == "unknown_key"
    clock["now"] += 31
    claims = await v.verify(_token_with_kid(signer, rotated_kid))
    assert claims.sub == "user_test1"
    assert fetched == [1, 1]


class _JwksHandler(BaseHTTPRequestHandler):
    document: dict = {"keys": []}
    hits = 0

    def do_GET(self):
        type(self).hits += 1
        body = json.dumps(type(self).document).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


async def test_jwks_fetches_reuse_one_http_client(signer, monkeypatch):
    _JwksHandler.document = signer.jwks
    _JwksHandler.hits = 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), _JwksHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    constructed = []
    real_client = httpx.AsyncClient

    class CountingClient(real_client):
        def __init__(self, *args, **kwargs):
            constructed.append(self)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(clerk_mod.httpx, "AsyncClient", CountingClient)
    url = f"http://127.0.0.1:{server.server_address[1]}/jwks"
    v = ClerkVerifier(ISSUER, url, [PARTY], jwks_ttl=0, jwks_refresh_min_interval=0)
    try:
        await v.verify(signer.token())
        await v.verify(signer.token())
        assert _JwksHandler.hits == 2
        assert len(constructed) == 1
        await v.aclose()
        assert constructed[0].is_closed
    finally:
        server.shutdown()
        server.server_close()


async def test_concurrent_cold_start_failures_share_one_fetch(signer):
    fetched = []
    started = asyncio.Event()
    release = asyncio.Event()

    class V(ClerkVerifier):
        async def fetch_jwks(self):
            fetched.append(1)
            started.set()
            await release.wait()
            raise httpx.ConnectError("clerk unavailable")

    v = V(ISSUER, "https://x/jwks", [PARTY])
    first = asyncio.create_task(v.verify(_token_with_kid(signer, "kid-missing")))
    await started.wait()
    rest = [asyncio.create_task(v.verify(_token_with_kid(signer, f"kid-missing-{i}"))) for i in range(19)]
    await asyncio.sleep(0.05)
    release.set()
    results = await asyncio.gather(first, *rest, return_exceptions=True)
    assert len(results) == 20
    assert all(isinstance(result, Exception) for result in results)
    assert fetched == [1]

    with pytest.raises(httpx.ConnectError):
        await v.verify(_token_with_kid(signer, "kid-missing-later"))
    assert fetched == [1]


async def test_malformed_jwks_refresh_keeps_serving_cached_keys(signer):
    fetched = []

    class V(ClerkVerifier):
        async def fetch_jwks(self):
            fetched.append(1)
            return ["not", "a", "jwks"]

    v = V(ISSUER, "https://x/jwks", [PARTY], jwks_ttl=0, jwks_refresh_min_interval=0)
    v.load_jwks(signer.jwks)
    claims = await v.verify(signer.token(sub="user_cached"))
    assert claims.sub == "user_cached"
    assert fetched == [1]


async def test_unparsable_jwks_key_keeps_serving_cached_keys(signer):
    fetched = []

    class V(ClerkVerifier):
        async def fetch_jwks(self):
            fetched.append(1)
            return {"keys": [{"kid": "kid-test", "kty": "RSA", "n": "??", "e": "AQAB"}]}

    v = V(ISSUER, "https://x/jwks", [PARTY], jwks_ttl=0, jwks_refresh_min_interval=0)
    v.load_jwks(signer.jwks)
    claims = await v.verify(signer.token(sub="user_cached"))
    assert claims.sub == "user_cached"
    assert fetched == [1]


async def test_empty_jwks_refresh_keeps_serving_cached_keys(signer):
    fetched = []

    class V(ClerkVerifier):
        async def fetch_jwks(self):
            fetched.append(1)
            return {"keys": []}

    v = V(ISSUER, "https://x/jwks", [PARTY], jwks_ttl=0, jwks_refresh_min_interval=0)
    v.load_jwks(signer.jwks)
    claims = await v.verify(signer.token(sub="user_cached"))
    assert claims.sub == "user_cached"
    assert fetched == [1]
    assert "kid-test" in v._keys


async def test_switching_event_loops_closes_the_previous_http_client(signer, monkeypatch):
    _JwksHandler.document = signer.jwks
    _JwksHandler.hits = 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), _JwksHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    constructed = []
    real_client = httpx.AsyncClient

    class CountingClient(real_client):
        def __init__(self, *args, **kwargs):
            constructed.append(self)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(clerk_mod.httpx, "AsyncClient", CountingClient)
    url = f"http://127.0.0.1:{server.server_address[1]}/jwks"
    v = ClerkVerifier(ISSUER, url, [PARTY], jwks_ttl=0, jwks_refresh_min_interval=0)
    try:
        claims = await v.verify(signer.token(sub="loop-one"))
        assert claims.sub == "loop-one"
        assert len(constructed) == 1
        first = constructed[0]
        assert not first.is_closed

        def run_other_loop() -> str:
            async def check() -> str:
                other = await v.verify(signer.token(sub="loop-two"))
                await v.aclose()
                return other.sub

            return asyncio.run(check())

        assert await asyncio.to_thread(run_other_loop) == "loop-two"
        assert first.is_closed
        assert len(constructed) == 2
        assert constructed[1].is_closed
    finally:
        server.shutdown()
        server.server_close()


async def test_pending_session_rejected(verifier, signer):
    with pytest.raises(AuthError) as exc:
        await verifier.verify(signer.token(sts="pending"))
    assert exc.value.code == "pending"


def test_issuer_from_publishable_key():
    encoded = base64.b64encode(b"empireo-test.clerk.accounts.dev$").decode().rstrip("=")
    assert issuer_from_publishable_key(f"pk_test_{encoded}") == ISSUER
    assert issuer_from_publishable_key("garbage") is None


def test_profile_from_clerk_user():
    data = {
        "id": "user_1",
        "username": "alex",
        "first_name": "Alex",
        "last_name": None,
        "image_url": "https://img.clerk.com/x",
        "primary_email_address_id": "idn_2",
        "email_addresses": [
            {"id": "idn_1", "email_address": "old@example.org"},
            {"id": "idn_2", "email_address": "alex@example.org"},
        ],
        "external_accounts": [{"provider": "oauth_github", "username": "alexfiorenza"}],
    }
    p = ClerkProfile.from_clerk_user(data)
    assert (p.email, p.display_name, p.github_login) == ("alex@example.org", "Alex", "alexfiorenza")
    assert p.avatar_url == "https://img.clerk.com/x"
