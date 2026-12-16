"""Outside development the process refuses the built-in registry hook secret."""

from __future__ import annotations

import pytest
from empireo_api.main import create_app
from empireo_api.settings import DEV_HOOK_SECRET, enforce_hook_secret, settings


def test_development_accepts_the_dev_secret():
    enforce_hook_secret("development", DEV_HOOK_SECRET)
    enforce_hook_secret("development", None)
    enforce_hook_secret("development", "")


@pytest.mark.parametrize("secret", [DEV_HOOK_SECRET, "", "   ", None])
def test_other_env_rejects_missing_or_dev_secret(secret):
    with pytest.raises(RuntimeError, match="EMPIREO_REGISTRY_HOOK_SECRET") as caught:
        enforce_hook_secret("production", secret)
    message = str(caught.value)
    assert "EMPIREO_ENV" in message
    assert DEV_HOOK_SECRET not in message


def test_other_env_accepts_a_real_secret():
    enforce_hook_secret("production", "a-real-hook-secret")
    enforce_hook_secret("Production", "a-real-hook-secret")


async def test_default_env_boots_with_the_dev_secret(monkeypatch):
    monkeypatch.setattr(settings, "env", "development")
    monkeypatch.setattr(settings, "registry_hook_secret", DEV_HOOK_SECRET)
    app = create_app()
    async with app.router.lifespan_context(app):
        return


@pytest.mark.parametrize("secret", [DEV_HOOK_SECRET, ""])
async def test_lifespan_refuses_outside_development(monkeypatch, secret):
    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setattr(settings, "registry_hook_secret", secret)
    app = create_app()
    with pytest.raises(RuntimeError, match="EMPIREO_REGISTRY_HOOK_SECRET") as caught:
        async with app.router.lifespan_context(app):
            pass
    assert DEV_HOOK_SECRET not in str(caught.value)


async def test_lifespan_boots_outside_development_with_a_real_secret(monkeypatch):
    monkeypatch.setattr(settings, "env", "staging")
    monkeypatch.setattr(settings, "registry_hook_secret", "staging-hook-secret")
    app = create_app()
    async with app.router.lifespan_context(app):
        return
