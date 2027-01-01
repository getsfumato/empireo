#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["cryptography>=42"]
# ///
"""Generate the key the API signs registry tokens with, and the JWKS the registry trusts.

Writes `infra/certs/token.key` (Ed25519 private key, PEM) and `infra/certs/jwks.json`. Both are ignored by git;
run this once per machine. A deployment names its own folder and key id: `--out DIR --kid KID`. The registry's `auth.token.jwks` points at the JWKS, so a token signed by this key
with `kid = empireo-dev` verifies without any libtrust key-id derivation.
"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

parser = argparse.ArgumentParser(description="The registry token key and its JWKS.")
parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "certs")
parser.add_argument("--kid", default="empireo-dev", help="EMPIREO_TOKEN_KID of the API")
parser.add_argument("--force", action="store_true", help="replace the key: every token signed with the old one stops working")


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def main() -> int:
    args = parser.parse_args()
    certs, kid = args.out, args.kid
    certs.mkdir(parents=True, exist_ok=True)
    key_path = certs / "token.key"
    jwks_path = certs / "jwks.json"
    if key_path.exists() and not args.force:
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
    jwks = {"keys": [{"kty": "OKP", "crv": "Ed25519", "x": b64url(raw), "kid": kid, "use": "sig", "alg": "EdDSA"}]}
    jwks_path.write_text(json.dumps(jwks, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {key_path} and {jwks_path} (kid={kid})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
