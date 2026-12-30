"""Outside development the process refuses the built-in registry hook secret."""

from __future__ import annotations

import pytest
from empireo_api.main import create_app
from empireo_api.settings import DEV_HOOK_SECRET, Settings, enforce_hook_secret, settings
from pydantic import ValidationError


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


async def test_development_boots_with_the_dev_secret(monkeypatch):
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


def test_an_unset_env_is_not_development(monkeypatch):
    monkeypatch.delenv("EMPIREO_ENV")
    unset = Settings(_env_file=None)
    assert unset.env != "development"
    with pytest.raises(RuntimeError, match="EMPIREO_REGISTRY_HOOK_SECRET"):
        enforce_hook_secret(unset.env, unset.registry_hook_secret)


def test_no_secret_is_printed():
    """Every setting that may hold one, by name, so a new one is caught here."""
    words = ("secret", "password", "token", "credential", "_key", "_url", "endpoint")
    plain = {
        "clerk_publishable_key", "token_issuer", "token_service", "token_key_path", "token_kid", "token_ttl_seconds",
        "mcp_public_key_file", "clerk_jwks_url", "clerk_api_url", "public_api_url", "pinned_search_url",
        "pinned_explain_url", "pinned_draft_url", "draft_token_ttl_seconds",
    }  # fmt: skip
    may_hold_one = {name for name in Settings.model_fields if any(w in name for w in words)} - plain
    assert {"credential_key", "clerk_secret_key", "database_url", "registry_hook_secret"} <= may_hold_one
    assert {name for name in may_hold_one if Settings.model_fields[name].repr} == set()


def test_a_setting_that_does_not_validate_keeps_its_value(monkeypatch):
    monkeypatch.setenv("EMPIREO_PORT", "sk_live_pasted_in_the_wrong_place")
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None)
    assert "sk_live" not in str(caught.value)


@pytest.mark.parametrize(
    "values",
    [
        {"ocr_provider": "openrouter"},
        {"ocr_model": "m"},
        {"ocr_provider": "openai-compatible", "ocr_model": "m"},
        {"ocr_provider": "openai-compatible", "ocr_model": "m", "ocr_base_url": "pages.example/v1"},
        {"ocr_provider": "openrouter", "ocr_model": "m", "ocr_base_url": "https://pages.example/v1"},
        *(
            {"ocr_provider": "openai-compatible", "ocr_model": "m", "ocr_base_url": address}
            for address in (
                "https://ada:hunter2@pages.example/v1",
                "https://pages.example/v1?key=hunter2",
                "https://pages.example/v1#a",
                "https://pages.example:port/v1",
                "https://pages..example/v1",
                "https://pages.example/v 1",
            )
        ),
    ],
)
def test_a_model_for_pages_the_runtime_would_refuse_is_refused_at_startup(values):
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None, **values)
    assert "hunter2" not in str(caught.value)
