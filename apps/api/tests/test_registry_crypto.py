from __future__ import annotations

from cryptography.fernet import Fernet
from empireo_api.registries import crypto
from empireo_api.settings import settings


def test_legacy_key_still_decrypts(monkeypatch):
    old = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "credential_key", old)
    monkeypatch.setattr(settings, "credential_keys", [])
    blob = crypto.encrypt("legacy-secret")
    assert crypto.decrypt(blob) == "legacy-secret"
    assert blob != b"legacy-secret"


def test_multifernet_opens_old_and_new_keys(monkeypatch):
    old = Fernet.generate_key().decode()
    new = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "credential_key", old)
    monkeypatch.setattr(settings, "credential_keys", [])
    legacy = crypto.encrypt("rotated-secret")

    monkeypatch.setattr(settings, "credential_keys", [new, old])
    monkeypatch.setattr(settings, "credential_key", old)
    assert crypto.decrypt(legacy) == "rotated-secret"
    assert crypto.needs_rotate(legacy) is True
    rewritten = crypto.rotate(legacy)
    assert crypto.decrypt(rewritten) == "rotated-secret"
    assert crypto.needs_rotate(rewritten) is False

    fresh = crypto.encrypt("rotated-secret")
    monkeypatch.setattr(settings, "credential_keys", [new])
    monkeypatch.setattr(settings, "credential_key", None)
    assert crypto.decrypt(fresh) == "rotated-secret"
    assert crypto.decrypt(rewritten) == "rotated-secret"
