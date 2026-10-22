from __future__ import annotations

import base64

import pytest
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
            return {"keys": []}

    v = V(ISSUER, "https://x/jwks", [PARTY])
    with pytest.raises(AuthError) as exc:
        await v.verify(signer.token())
    assert exc.value.code == "unknown_key"
    assert fetched == [1]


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
