"""Which registry client reads a brain, and with what.

Hosted brains are read with a pull token this API mints for itself. External brains are read anonymously or with
the credential the linker stored, and only when the repository's host is allowed and matches the credential's
host: a credential is never offered to a host somebody typed into a form. Every client is built per call,
authenticated in process, and kept away from the Docker credential store.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import Brain, RegistryCredential
from empireo_api.db.base import utcnow
from empireo_api.registries.crypto import CredentialsUnavailable, decrypt, needs_rotate, rotate
from empireo_api.registries.hosts import canonical_host, host_is_allowed, parse_ecr_host
from empireo_api.registries.providers import DecryptedCredential, for_host
from empireo_api.registries.providers.oci import ProviderError
from empireo_api.registries.ssrf import SsrfRejected, connect_host, parse_registry_host
from empireo_api.registry_token.keys import SigningKey, mint
from empireo_api.settings import settings


class RegistryRefused(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class RegistryAccess:
    client: Any
    repository: str  # what the client is handed (docker.io becomes registry-1.docker.io)
    display: str  # what people see
    host: str
    insecure: bool
    anonymous: bool
    hosted: bool = False


def host_of(repository: str) -> str:
    return repository.split("/", 1)[0].lower()


def _oras_registry(hostname: str, insecure: bool) -> Any:
    import oras.provider  # type: ignore[import-untyped]

    return oras.provider.Registry(hostname=hostname, insecure=insecure, auth_backend="token")


def _wrap(registry: Any, insecure: bool) -> Any:
    from boltzmann.distribution.oras_client import OrasRegistryClient

    client = OrasRegistryClient(insecure=insecure, registry=registry)
    import logging

    logging.getLogger("oras").setLevel(logging.CRITICAL)
    registry.auth._auth_config = {"auths": {}, "credsStore": None, "credHelpers": {}}
    return client


def hosted_access(
    repository: str, key: SigningKey, actions: tuple[str, ...] = ("pull",), *, timeout: float | None = None
) -> RegistryAccess:
    """The hosted registry, with a token for this one repository: to pull, unless the caller says more. `timeout` is for
    a client that must not hold its thread when the registry stops answering: it does not retry either."""
    name = repository.split("/", 1)[1]
    registry = _oras_registry(settings.registry_host, settings.registry_insecure)
    from oras.auth import TokenAuth  # type: ignore[import-untyped]

    class HostedPullAuth(TokenAuth):
        """One service identity per client. ORAS checks token before calling get_auth_header."""

        def __init__(self) -> None:
            super().__init__()
            self.token = self._issue()

        def _issue(self) -> str:
            return mint(
                key,
                issuer=settings.token_issuer,
                audience=settings.token_service,
                subject="empireo/reader",
                access=[{"type": "repository", "name": name, "actions": [*actions]}],
                ttl_seconds=settings.token_ttl_seconds,
            ).token

        def get_auth_header(self) -> dict[str, str]:
            return {"Authorization": f"Bearer {self._issue()}"}

    registry.auth = HostedPullAuth()
    if timeout is not None:
        registry.session.request = functools.partial(registry.session.request, timeout=timeout)
        once = getattr(type(registry).do_request, "__wrapped__", type(registry).do_request)
        registry.do_request = functools.partial(once, registry)
    return RegistryAccess(
        _wrap(registry, settings.registry_insecure),
        repository,
        repository,
        host_of(repository),
        settings.registry_insecure,
        False,
        hosted=True,
    )


def external_access(
    repository: str,
    username: str | None = None,
    token: str | None = None,
    config: dict | None = None,
) -> RegistryAccess:
    """An external registry over TLS, with Basic credentials when the linker stored some.

    The ORAS session is wrapped so DNS is checked and pinned on every hop, redirects are re-validated, and the
    stored credential is not sent to an untrusted token realm.
    """

    display = repository
    host = canonical_host(host_of(repository))
    try:
        parse_registry_host(connect_host(host) if host == "docker.io" else host)
    except SsrfRejected as exc:
        raise RegistryRefused(exc.code, exc.message) from exc
    provider = for_host(host)
    ref = provider.normalize_ref(repository if "/" in repository else f"{host}/{repository}")
    effective = f"{ref.connect_host}/{ref.name}"
    registry = _oras_registry(ref.connect_host, False)
    from empireo_api.registries.guarded_requests import install_guard

    install_guard(registry.session, host, config)
    if username and token:
        registry.auth.set_basic_auth(username, token)
    return RegistryAccess(_wrap(registry, False), effective, display, host, False, not (username and token))


async def access_for(session: AsyncSession, brain: Brain, key: SigningKey | None) -> RegistryAccess:
    if brain.provider == "hosted":
        if key is None:
            raise RegistryRefused("token_key_missing", "the registry token key is not configured")
        return hosted_access(brain.repository, key)
    host = canonical_host(host_of(brain.repository))
    from empireo_api.registries.service import guard_host

    username = token = None
    config: dict | None = None
    provider_id: str | None = None
    credential = None
    if brain.external_credential_id is not None:
        credential = await session.get(RegistryCredential, brain.external_credential_id)
        if credential is not None and credential.host == host:
            provider_id = credential.provider
    if not host_is_allowed(host, provider_id):
        raise RegistryRefused("host_not_allowed", f"{host} is not an allowed external registry")
    try:
        await guard_host(host)
    except SsrfRejected as exc:
        raise RegistryRefused(exc.code, exc.message) from exc
    if credential is not None and credential.host == host:
        try:
            username, token = credential.username, decrypt(credential.token_ciphertext)
            if needs_rotate(credential.token_ciphertext):
                credential.token_ciphertext = rotate(credential.token_ciphertext)
        except CredentialsUnavailable as exc:
            raise RegistryRefused("credentials_unavailable", str(exc)) from exc
        config = dict(credential.config or {})
        credential.last_used_at = utcnow()
        await session.commit()
        if parse_ecr_host(host) is not None or provider_id == "ecr":
            username, token = await _ecr_basic(brain.repository, username, token, config)
    return external_access(brain.repository, username, token, config)


async def _ecr_basic(repository: str, username: str, secret: str, config: dict | None) -> tuple[str, str]:
    """Exchange IAM keys for the 12-hour ECR Basic credential. IAM secrets never go to the registry."""
    import base64

    provider = for_host(repository.split("/", 1)[0], "ecr")
    ref = provider.normalize_ref(repository)
    try:
        auth = await provider.authenticate(
            ref, DecryptedCredential(username=username, secret=secret, config=config or {}), ("pull",)
        )
    except ProviderError as exc:
        raise RegistryRefused(exc.code, exc.message) from exc
    decoded = base64.b64decode(auth.value.encode("ascii")).decode("utf-8")
    user, _, password = decoded.partition(":")
    if user != "AWS" or not password:
        raise RegistryRefused("auth_failed", "Amazon ECR returned an unusable registry credential")
    return user, password
