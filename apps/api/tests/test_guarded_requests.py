from __future__ import annotations

import pytest
import requests
from empireo_api.registries.guarded_requests import GuardedRegistryError, install_guard
from empireo_api.registries.ssrf import resolve_host_sync


def test_guarded_session_refuses_a_rebound_private_answer(monkeypatch):
    answers = [["1.1.1.1"], ["10.0.0.5"]]

    def resolve(host: str, port: int) -> list[str]:
        return answers.pop(0) if answers else ["10.0.0.5"]

    monkeypatch.setattr("empireo_api.registries.ssrf.resolve_host_sync", resolve)
    session = requests.Session()
    install_guard(session, "harbor.example")
    with pytest.raises(GuardedRegistryError) as caught:
        session.get("https://harbor.example/v2/")
    assert caught.value.code == "ssrf_rejected"


def test_guarded_session_refuses_credentials_on_a_foreign_realm(monkeypatch):
    monkeypatch.setattr("empireo_api.registries.ssrf.resolve_host_sync", lambda host, port: ["1.1.1.1"])
    session = requests.Session()
    install_guard(session, "ghcr.io")
    with pytest.raises(GuardedRegistryError) as caught:
        session.get("https://tokens.elsewhere.example/token", headers={"Authorization": "Basic abc"})
    assert caught.value.code == "untrusted_realm"


def test_resolve_host_sync_is_the_live_lookup():
    assert callable(resolve_host_sync)
