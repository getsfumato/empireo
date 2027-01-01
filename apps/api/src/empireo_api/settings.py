"""Build clients with explicit per-request credentials. Scrub inherited registry settings."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from empireo_api.plans import PLANS

# The registry hook accepts this value only when EMPIREO_ENV is exactly "development".
DEV_HOOK_SECRET = "dev-registry-hook-secret"
MAX_TOKEN_TTL_SECONDS = 60
# A draft job waits, reads and publishes with the tokens it was sent with, so they last longer (ADR-0012). Only the
# private runtime ever has them. No handle spells the subject.
MAX_DRAFT_TOKEN_TTL_SECONDS = 3600
DRAFT_SUBJECT = "empireo/drafts"
DRAFT_SUFFIX = "-draft"

SCRUBBED_ENV = (
    "VITRUVIO_REGISTRY_USERNAME",
    "VITRUVIO_REGISTRY_TOKEN",
    "DOCKER_USERNAME",
    "DOCKER_TOKEN",
    "DOCKER_PASSWORD",
    # The CLI's selection variables would make every request operate on one operator-chosen brain.
    "VITRUVIO_ACTOR_ID",
    "VITRUVIO_BRAIN",
    "VITRUVIO_CONFIG",
    "VITRUVIO_PROJECT",
)


def scrub_environment() -> list[str]:
    """Remove process-global vitruvio/docker credentials and selectors. Returns what was removed, for the log."""
    removed = [name for name in SCRUBBED_ENV if os.environ.pop(name, None) is not None]
    return removed


def enforce_hook_secret(env: str, secret: str | None) -> None:
    """Refuse to boot outside development when the registry hook secret is missing or still the dev default.

    The error names the variables and never includes the secret.
    """
    if env == "development":
        return
    if secret is None or secret.strip() == "" or secret == DEV_HOOK_SECRET:
        raise RuntimeError(
            "EMPIREO_REGISTRY_HOOK_SECRET must be set to a non-default value when EMPIREO_ENV is not 'development'"
        )


class Settings(BaseSettings):
    # a setting that does not validate must not print what was in it: hide_input_in_errors
    model_config = SettingsConfigDict(
        env_prefix="EMPIREO_", env_file=(".env", "apps/api/.env"), extra="ignore", hide_input_in_errors=True
    )

    # Exactly "development" keeps the dev hook secret. Any other value refuses to boot with it, and so does a
    # deployment that forgot to say: development has to be asked for.
    env: str = "production"
    host: str = "127.0.0.1"
    port: int = 8000
    database_url: str = Field(default="postgresql+asyncpg://empireo:empireo@localhost:5432/empireo", repr=False)
    redis_url: str = Field(default="redis://localhost:6379/0", repr=False)
    # How long a worker may hold an install or index lock. Expiry mid-run fails the row.
    job_lock_ttl_ms: int = 10 * 60 * 1000
    # How long linking or re-reading a brain keeps its request open before the worker takes over. Below the two minutes
    # a hosted web proxy waits for an API that says nothing.
    index_request_seconds: float = Field(default=60, gt=0, le=100)

    media_backend: Literal["local", "s3"] = "local"
    media_dir: Path = Path(".empireo-media")
    media_endpoint: str | None = Field(default=None, repr=False)  # a URL may carry credentials
    media_bucket: str | None = None
    media_region: str = "us-east-1"
    media_access_key: str | None = Field(default=None, repr=False)
    media_secret_key: str | None = Field(default=None, repr=False)

    billing_enabled: bool = False
    # Polar holds the payment. "production" takes real money, and goes with EMPIREO_ENV=production alone: with billing
    # on, each refuses to start without the other (ADR-0010, enforce_billing).
    polar_server: Literal["sandbox", "production"] = "sandbox"
    polar_access_token: str | None = Field(default=None, repr=False)
    polar_webhook_secret: str | None = Field(default=None, repr=False)
    # the plans on offer, in order: {"plan": "Polar product id"}
    polar_products: dict[str, str] = Field(default_factory=dict)
    # the same plans paid by the year, which at Polar are products of their own
    polar_yearly_products: dict[str, str] = Field(default_factory=dict)
    # products no longer on offer that somebody may still pay for or have: {"Polar product id": "plan"}
    polar_retired_products: dict[str, str] = Field(default_factory=dict)
    # Polar's meter for storage over a paid plan (users/polar_catalogue.py). Without it, that storage is not charged.
    polar_storage_meter: str | None = None

    # Brain reader
    cache_dir: Path = Field(default=Path(".empireo-cache"), description="Where installed brains live")
    max_brain_bytes: int = 2 * 1024**3
    cache_max_bytes: int = 50 * 1024**3
    # Opening or re-planning a proposal copies a workspace and fetches the offered history.
    proposal_open_max_per_minute: int = Field(default=30, ge=1, le=600)
    external_registry_hosts: list[str] = Field(default_factory=lambda: ["docker.io", "ghcr.io"])
    # When true, a public HTTPS hostname that passes the SSRF guard may be used even if it is not on the allow-list.
    allow_custom_external_registries: bool = False
    # How often the worker HEADs linked external brains. 0 disables polling; webhooks and manual sync still run.
    external_poll_interval_seconds: int = Field(default=300, ge=0)
    external_poll_batch: int = Field(default=25, ge=1, le=200)
    external_webhook_max_bytes: int = Field(default=64 * 1024, ge=1024, le=1024 * 1024)
    external_webhook_max_per_minute: int = Field(default=30, ge=1, le=600)
    # Remote search, explain, draft ingestion and verified publication against BYO registries.
    # Off by default. Hosted queries and drafts ignore this flag.
    external_runtime_enabled: bool = False
    # Fernet key (urlsafe base64, 32 bytes) for stored registry credentials: `python -c "from cryptography.fernet import
    # Fernet; print(Fernet.generate_key().decode())"`. Without it, credentials cannot be saved.
    credential_key: str | None = Field(default=None, repr=False)
    # MultiFernet key list, newest first. EMPIREO_CREDENTIAL_KEYS='["new","old"]' or a comma-separated pair.
    # The legacy single key is appended when it is not already in this list, so rotation is additive.
    credential_keys: list[str] = Field(default_factory=list, repr=False)

    @model_validator(mode="after")
    def _ocr_is_complete(self) -> Settings:
        """The rules of the runtime, which would refuse every job: what a job was sent with cannot be changed later."""
        if bool(self.ocr_provider) != bool(self.ocr_model):
            raise ValueError("EMPIREO_OCR_PROVIDER and EMPIREO_OCR_MODEL go together")
        if self.ocr_base_url:
            try:
                address = urlsplit(self.ocr_base_url)
                # A port that is no number and a name with an empty label only fail once they are asked for.
                usable = bool(address.hostname and address.hostname.encode("idna")) and address.port != 0
            except ValueError:
                usable = False
            if (
                not usable
                or address.scheme not in {"http", "https"}
                or re.search(r"[\s\x00-\x1f\x7f]", self.ocr_base_url)
            ):
                raise ValueError("EMPIREO_OCR_BASE_URL must be an http or https address")
            if address.username or address.password or address.query or address.fragment:
                raise ValueError("EMPIREO_OCR_BASE_URL must not contain credentials, query parameters or a fragment")
        if self.ocr_base_url and self.ocr_provider not in {"ollama", "openai-compatible"}:
            raise ValueError("EMPIREO_OCR_BASE_URL is for ollama and openai-compatible")
        if self.ocr_provider == "openai-compatible" and not self.ocr_base_url:
            raise ValueError("openai-compatible needs EMPIREO_OCR_BASE_URL")
        return self

    @property
    def ocr_recipient(self) -> str | None:
        """Who receives the pages, as a person is told before agreeing to it. None when no model is configured."""
        if not self.ocr_provider or not self.ocr_model:
            return None
        if self.ocr_base_url:
            return urlsplit(self.ocr_base_url).hostname
        return self.ocr_provider

    @field_validator("credential_keys", mode="before")
    @classmethod
    def _split_credential_keys(cls, value: object) -> object:
        if value is None or value == "":
            return []
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                return value
            return [part.strip() for part in text.split(",") if part.strip()]
        return value

    # Hosted registry
    mcp_public_key_file: Path | None = None
    mcp_draft_public_key_file: Path | None = Field(default=None, repr=False)
    pinned_search_url: str = ""
    pinned_explain_url: str = ""
    runtime_ca_file: Path | None = None
    pinned_draft_url: str = ""
    draft_idempotency_enabled: bool = False
    draft_retention_enabled: bool = False
    draft_source_bucket: str = ""
    protected_repositories: list[str] = Field(default_factory=list)
    promotion_enabled: bool = False
    allow_ssh_approval: bool = False
    passkey_origin: str = ""
    draft_staging_bytes: int = Field(default=64 * 1024 * 1024, ge=0)
    # Who reads the scanned pages of drafts. The key is the worker's; it never comes here.
    ocr_provider: Literal["", "openrouter", "openai", "anthropic", "ollama", "openai-compatible"] = ""
    ocr_model: str = Field(default="", max_length=200)
    ocr_base_url: str = Field(default="", max_length=300, repr=False)
    ocr_max_pages: int = Field(default=100, ge=1, le=2048)
    draft_upload_endpoint: str = Field(default="", repr=False)
    draft_upload_access_key: str = Field(default="", repr=False)
    draft_upload_secret_key: str = Field(default="", repr=False)
    draft_token_ttl_seconds: int = Field(default=MAX_DRAFT_TOKEN_TTL_SECONDS, ge=60, le=MAX_DRAFT_TOKEN_TTL_SECONDS)
    runtime_token: str = Field(default="", repr=False)
    registry_host: str = "localhost:5050"
    registry_insecure: bool = True
    token_issuer: str = "empireo"
    token_service: str = "empireo-registry"
    token_key_path: Path = Path("infra/certs/token.key")
    token_kid: str = "empireo-dev"
    token_ttl_seconds: int = Field(default=MAX_TOKEN_TTL_SECONDS, ge=1, le=MAX_TOKEN_TTL_SECONDS)
    registry_hook_secret: str = Field(default=DEV_HOOK_SECRET, repr=False)

    # Clerk. The web app's keys are accepted under their own names so one env file can feed both processes.
    cli_client_id: str | None = None
    cli_allow_missing_audience: bool = False
    public_api_url: str = "http://localhost:3000/api"
    clerk_publishable_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("EMPIREO_CLERK_PUBLISHABLE_KEY", "NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY"),
    )
    clerk_secret_key: str | None = Field(
        default=None, repr=False, validation_alias=AliasChoices("EMPIREO_CLERK_SECRET_KEY", "CLERK_SECRET_KEY")
    )
    clerk_webhook_secret: str | None = Field(
        default=None,
        repr=False,
        validation_alias=AliasChoices("EMPIREO_CLERK_WEBHOOK_SECRET", "CLERK_WEBHOOK_SIGNING_SECRET"),
    )
    clerk_issuer: str | None = Field(
        default=None, description="Frontend API URL; derived from the publishable key when unset"
    )
    clerk_jwks_url: str | None = Field(default=None, description="Defaults to <issuer>/.well-known/jwks.json")
    clerk_authorized_parties: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    clerk_leeway_seconds: int = 10
    clerk_api_url: str = "https://api.clerk.com"

    # Web
    api_prefix: str = "/api"

    @property
    def clerk_issuer_resolved(self) -> str | None:
        if self.clerk_issuer:
            return self.clerk_issuer.rstrip("/")
        if self.clerk_publishable_key:
            return issuer_from_publishable_key(self.clerk_publishable_key)
        return None

    @property
    def clerk_jwks_url_resolved(self) -> str | None:
        if self.clerk_jwks_url:
            return self.clerk_jwks_url
        issuer = self.clerk_issuer_resolved
        return f"{issuer}/.well-known/jwks.json" if issuer else None


def enforce_billing(config: Settings) -> None:
    """Refuse to boot with billing on and Polar incomplete, or on the wrong side. The error never includes a value.

    In production the sandbox would sell a plan for a test card; anywhere else the real server would charge for a test.
    """
    if not config.billing_enabled:
        return
    if (config.polar_server == "production") != (config.env == "production"):
        raise RuntimeError("EMPIREO_POLAR_SERVER must be 'production' when EMPIREO_ENV is, and 'sandbox' anywhere else")
    if not (config.polar_access_token or "").strip() or not (config.polar_webhook_secret or "").strip():
        raise RuntimeError("EMPIREO_BILLING_ENABLED needs EMPIREO_POLAR_ACCESS_TOKEN and EMPIREO_POLAR_WEBHOOK_SECRET")
    plans = list(config.polar_products)
    products = [*config.polar_products.values(), *config.polar_yearly_products.values()]
    if any(plan not in PLANS or not PLANS[plan].available or not PLANS[plan].month for plan in plans):
        raise RuntimeError("EMPIREO_POLAR_PRODUCTS: only a paid plan marked available in plans.json can be sold")
    if any(plan not in config.polar_products or not PLANS[plan].year for plan in config.polar_yearly_products):
        raise RuntimeError("EMPIREO_POLAR_YEARLY_PRODUCTS: only a plan in EMPIREO_POLAR_PRODUCTS with a yearly price")
    if any(plan not in PLANS for plan in config.polar_retired_products.values()):
        raise RuntimeError("EMPIREO_POLAR_RETIRED_PRODUCTS: each product id with a plan of plans.json")
    if any(not product.strip() for product in products) or len(set(products)) < len(products):
        raise RuntimeError(
            "EMPIREO_POLAR_(YEARLY_)PRODUCTS: each plan needs a product of its own, and another for the year"
        )


def issuer_from_publishable_key(key: str) -> str | None:
    """pk_test_<base64(frontend-api-domain + '$')> -> https://frontend-api-domain."""
    import base64

    try:
        _, _, encoded = key.strip().partition("_test_") if "_test_" in key else key.strip().partition("_live_")
        padded = encoded + "=" * (-len(encoded) % 4)
        domain = base64.b64decode(padded).decode("ascii").rstrip("$")
    except Exception:  # noqa: BLE001 - a malformed key is simply not a key
        return None
    return f"https://{domain}" if domain else None


settings = Settings()
