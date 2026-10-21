"""Process configuration, and the one thing the process must not inherit.

The registry client vitruvio builds reads `VITRUVIO_REGISTRY_USERNAME`/`VITRUVIO_REGISTRY_TOKEN` (and the
`DOCKER_*` spellings) from the environment and offers them to whatever host a reference names. In a service that
reads brains on behalf of many users that is a credential leak waiting for a user-supplied repository, so the
variables are scrubbed at import time and every registry client is built explicitly, per request, with the
credential that request is entitled to (see `empireo_api.brains.reader`).
"""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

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


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EMPIREO_", env_file=".env", extra="ignore")

    host: str = "127.0.0.1"
    port: int = 8000
    database_url: str = "postgresql+asyncpg://empireo:empireo@localhost:5432/empireo"
    redis_url: str = "redis://localhost:6379/0"

    # Brain reader
    cache_dir: Path = Field(default=Path(".empireo-cache"), description="Where installed brains live")
    max_brain_bytes: int = 2 * 1024**3
    cache_max_bytes: int = 50 * 1024**3
    external_registry_hosts: list[str] = Field(default_factory=lambda: ["docker.io", "ghcr.io"])

    # Hosted registry
    registry_host: str = "localhost:5050"
    registry_insecure: bool = True
    token_issuer: str = "empireo"
    token_service: str = "empireo-registry"
    token_key_path: Path = Path("infra/certs/token.key")
    token_kid: str = "empireo-dev"
    token_ttl_seconds: int = 300
    registry_hook_secret: str = "dev-registry-hook-secret"

    # Clerk
    clerk_jwks_url: str | None = None
    clerk_issuer: str | None = None
    clerk_webhook_secret: str | None = None


settings = Settings()
