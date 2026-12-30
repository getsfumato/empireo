"""The contract every registry adapter implements.

Adding a provider is one module that implements this protocol, one `register()` call, and tests. Callers never
branch on provider id: they ask the registry for an adapter and use these methods.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class NormalizedRef:
    host: str  # canonical host stored on the credential and the brain (docker.io, not registry-1.docker.io)
    repository: str  # full reference host/namespace/name
    name: str  # repository path without the host
    connect_host: str  # hostname the adapter dials


@dataclass
class DecryptedCredential:
    username: str
    secret: str
    config: dict[str, Any] = field(default_factory=dict)
    credential_id: str | None = None
    owner_id: str | None = None


@dataclass
class DelegatedAuth:
    scheme: str  # Bearer | Basic
    value: str
    expires_at: datetime | None = None


@dataclass
class CapabilityReport:
    reachable: bool
    can_pull: bool
    can_push: bool
    auth_scheme: str | None
    error_code: str | None = None
    status: str = "unverified"  # unverified | active | auth_failed | unreachable


@dataclass
class HeadResult:
    digest: str | None
    etag: str | None
    status: int
    retry_after: int | None = None


@dataclass
class WebhookPushEvent:
    repository: str
    tag: str | None
    digest: str | None


class RegistryProvider(Protocol):
    id: str
    supports_custom_host: bool
    supports_if_match_tag: bool

    def normalize_ref(self, repository: str) -> NormalizedRef: ...

    def validate_config(self, host: str, config: dict[str, Any]) -> None: ...

    async def authenticate(
        self, ref: NormalizedRef, cred: DecryptedCredential | None, actions: tuple[str, ...]
    ) -> DelegatedAuth: ...

    async def check_capabilities(
        self, host: str, cred: DecryptedCredential, sample_repo: str | None = None
    ) -> CapabilityReport: ...

    async def head_manifest(
        self, ref: NormalizedRef, tag: str, auth: DelegatedAuth, etag: str | None = None
    ) -> HeadResult: ...

    def verify_webhook(self, headers: Mapping[str, str], body: bytes, secret: str) -> list[WebhookPushEvent]: ...

    async def registry_client_auth(self, ref: NormalizedRef, cred: DecryptedCredential) -> tuple[str, str]:
        """Username and password the registry client should present. Default: the stored credential."""
        ...
