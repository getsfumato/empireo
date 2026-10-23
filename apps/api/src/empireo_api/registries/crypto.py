"""Stored credentials never sit in clear: Fernet under EMPIREO_CREDENTIAL_KEY."""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from empireo_api.settings import settings


class CredentialsUnavailable(Exception):
    """No key configured, or a ciphertext this key cannot open."""


def _fernet() -> Fernet:
    if not settings.credential_key:
        raise CredentialsUnavailable("EMPIREO_CREDENTIAL_KEY is not set")
    try:
        return Fernet(settings.credential_key.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise CredentialsUnavailable("EMPIREO_CREDENTIAL_KEY is not a Fernet key") from exc


def encrypt(token: str) -> bytes:
    return _fernet().encrypt(token.encode("utf-8"))


def decrypt(blob: bytes) -> str:
    try:
        return _fernet().decrypt(blob).decode("utf-8")
    except InvalidToken as exc:
        raise CredentialsUnavailable("the stored credential cannot be decrypted with this key") from exc
