"""OpenSSH public keys: parse the one-line form and fingerprint it exactly as `ssh-keygen -l -E sha256` does."""

from __future__ import annotations

import base64
import binascii
import hashlib
import struct
from dataclasses import dataclass

KEY_TYPES = frozenset(
    {
        "ssh-ed25519",
        "ssh-rsa",
        "ecdsa-sha2-nistp256",
        "ecdsa-sha2-nistp384",
        "ecdsa-sha2-nistp521",
        "sk-ssh-ed25519@openssh.com",
        "sk-ecdsa-sha2-nistp256@openssh.com",
    }
)


@dataclass(frozen=True)
class PublicKey:
    key_type: str
    blob: bytes
    comment: str | None

    @property
    def line(self) -> str:
        return f"{self.key_type} {base64.b64encode(self.blob).decode('ascii')}"

    @property
    def fingerprint(self) -> str:
        return "SHA256:" + base64.b64encode(hashlib.sha256(self.blob).digest()).decode("ascii").rstrip("=")


def parse_public_key(text: str) -> PublicKey:
    parts = text.strip().split(None, 2)
    if len(parts) < 2:
        raise ValueError("expected '<type> <base64> [comment]'")
    key_type, encoded = parts[0], parts[1]
    comment = parts[2].strip() if len(parts) == 3 else None
    if key_type not in KEY_TYPES:
        raise ValueError(f"unsupported key type {key_type}")
    try:
        blob = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("the key is not valid base64") from exc
    # The blob starts with its own type as a length-prefixed string; it must agree with the prefix.
    if len(blob) < 4:
        raise ValueError("the key is truncated")
    (length,) = struct.unpack(">I", blob[:4])
    if blob[4 : 4 + length].decode("ascii", "replace") != key_type:
        raise ValueError("the key's type prefix does not match its contents")
    return PublicKey(key_type=key_type, blob=blob, comment=comment or None)
