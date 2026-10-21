#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["cryptography>=42"]
# ///
"""Generate the development key the API signs registry tokens with, and the JWKS the registry trusts.

Writes `infra/certs/token.key` (Ed25519 private key, PEM) and `infra/certs/jwks.json`. Both are ignored by git;
run this once per machine. The registry's `auth.token.jwks` points at the JWKS, so a token signed by this key
with `kid = empireo-dev` verifies without any libtrust key-id derivation.
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

KID = "empireo-dev"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def main() -> int:
    certs = Path(__file__).resolve().parents[1] / "certs"
    certs.mkdir(parents=True, exist_ok=True)
    key_path = certs / "token.key"
    jwks_path = certs / "jwks.json"
    if key_path.exists() and "--force" not in sys.argv:
        print(f"{key_path} exists; pass --force to replace it")
        return 0
    private = ed25519.Ed25519PrivateKey.generate()
    key_path.write_bytes(
        private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key_path.chmod(0o600)
    raw = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    jwks = {"keys": [{"kty": "OKP", "crv": "Ed25519", "x": b64url(raw), "kid": KID, "use": "sig", "alg": "EdDSA"}]}
    jwks_path.write_text(json.dumps(jwks, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {key_path} and {jwks_path} (kid={KID})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
