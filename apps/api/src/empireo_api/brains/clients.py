"""Which registry client reads a brain, and with what.

Hosted brains are read with a pull token this API mints for itself. External brains (Docker Hub, GHCR) are read
anonymously or with the credential the linker stored, and only when the repository's host is on the allow-list
and matches the credential's host: a credential is never offered to a host somebody typed into a form. Every
client is built per call, authenticated in process, and kept away from the Docker credential store.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import Brain, RegistryCredential
from empireo_api.db.base import utcnow
from empireo_api.registries.crypto import CredentialsUnavailable, decrypt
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


def external_access(repository: str, username: str | None = None, token: str | None = None) -> RegistryAccess:
    """An external registry over TLS, with Basic credentials when the linker stored some."""

    display = repository
    effective = (
        "registry-1.docker.io/" + repository.split("/", 1)[1] if host_of(repository) == "docker.io" else repository
    )
    registry = _oras_registry(host_of(effective), False)
    if username and token:
        registry.auth.set_basic_auth(username, token)
    return RegistryAccess(
        _wrap(registry, False), effective, display, host_of(repository), False, not (username and token)
    )


async def access_for(session: AsyncSession, brain: Brain, key: SigningKey | None) -> RegistryAccess:
    if brain.provider == "hosted":
        if key is None:
            raise RegistryRefused("token_key_missing", "the registry token key is not configured")
        return hosted_access(brain.repository, key)
    host = host_of(brain.repository)
    if host not in settings.external_registry_hosts:
        raise RegistryRefused("host_not_allowed", f"{host} is not an allowed external registry")
    username = token = None
    if brain.external_credential_id is not None:
        credential = await session.get(RegistryCredential, brain.external_credential_id)
        if credential is not None and credential.host == host:
            try:
                username, token = credential.username, decrypt(credential.token_ciphertext)
            except CredentialsUnavailable as exc:
                raise RegistryRefused("credentials_unavailable", str(exc)) from exc
            credential.last_used_at = utcnow()
            await session.commit()
    return external_access(brain.repository, username, token)
