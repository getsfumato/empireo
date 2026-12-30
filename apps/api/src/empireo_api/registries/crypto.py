"""Stored credentials never sit in clear: MultiFernet under EMPIREO_CREDENTIAL_KEYS.

The first key encrypts. Every configured key can decrypt, so a rotation is: prepend the new key, keep the old
one until every ciphertext has been rewritten, then drop the old key. EMPIREO_CREDENTIAL_KEY remains accepted
as a single-key fallback so existing deployments keep opening credentials written before MultiFernet.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from empireo_api.settings import settings


class CredentialsUnavailable(Exception):
    """No key configured, or a ciphertext none of the configured keys can open."""


def configured_keys() -> list[str]:
    keys: list[str] = []
    for raw in settings.credential_keys:
        key = raw.strip()
        if key and key not in keys:
            keys.append(key)
    legacy = (settings.credential_key or "").strip()
    if legacy and legacy not in keys:
        keys.append(legacy)
    return keys


def _fernets() -> list[Fernet]:
    keys = configured_keys()
    if not keys:
        raise CredentialsUnavailable("EMPIREO_CREDENTIAL_KEYS or EMPIREO_CREDENTIAL_KEY is not set")
    fernets: list[Fernet] = []
    for key in keys:
        try:
            fernets.append(Fernet(key.encode("ascii")))
        except (ValueError, TypeError) as exc:
            raise CredentialsUnavailable("a configured credential key is not a Fernet key") from exc
    return fernets


def _multi() -> MultiFernet:
    return MultiFernet(_fernets())


def encrypt(token: str) -> bytes:
    return _multi().encrypt(token.encode("utf-8"))


def decrypt(blob: bytes) -> str:
    try:
        return _multi().decrypt(blob).decode("utf-8")
    except InvalidToken as exc:
        raise CredentialsUnavailable("the stored credential cannot be decrypted with this key") from exc


def rotate(blob: bytes) -> bytes:
    """Re-encrypt under the primary key. Already-primary ciphertexts are returned unchanged."""
    try:
        return _multi().rotate(blob)
    except InvalidToken as exc:
        raise CredentialsUnavailable("the stored credential cannot be decrypted with this key") from exc


def needs_rotate(blob: bytes) -> bool:
    """True when the ciphertext opens, but not with the primary key alone."""
    fernets = _fernets()
    try:
        fernets[0].decrypt(blob)
        return False
    except InvalidToken:
        decrypt(blob)
        return True
