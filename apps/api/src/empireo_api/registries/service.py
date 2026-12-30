"""Probe a stored credential and persist the result on the credential and on brains that use it."""

from __future__ import annotations

import logging
import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import Brain, RegistryCredential
from empireo_api.db.base import utcnow
from empireo_api.registries.crypto import CredentialsUnavailable, decrypt, needs_rotate, rotate
from empireo_api.registries.hosts import canonical_host
from empireo_api.registries.providers import CapabilityReport, DecryptedCredential, UnknownProvider, for_host
from empireo_api.registries.providers.oci import ProviderError
from empireo_api.registries.ssrf import SsrfRejected, assert_safe_host, connect_host

log = logging.getLogger("empireo.registries")

# OCI distribution repository name: lowercase path components.
_REPOSITORY_NAME = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)+$")


def repository_name(repository: str) -> str:
    return repository.split("/", 1)[1] if "/" in repository else repository


def parse_sample_repository(value: str, host: str) -> str:
    """Return the repository name. Strip the host only when the first segment is that host or a Docker alias."""
    raw = value.strip().strip("/")
    first, _, rest = raw.partition("/")
    if rest and canonical_host(first) == canonical_host(host):
        raw = rest
    if not _REPOSITORY_NAME.fullmatch(raw):
        raise ProviderError("bad_repository", "a repository is <namespace>/<name> or <host>/<namespace>/<name>")
    return raw


async def guard_host(host: str) -> None:
    await assert_safe_host(connect_host(canonical_host(host)))


def decrypted(credential: RegistryCredential) -> DecryptedCredential:
    secret = decrypt(credential.token_ciphertext)
    if needs_rotate(credential.token_ciphertext):
        credential.token_ciphertext = rotate(credential.token_ciphertext)
    return DecryptedCredential(
        username=credential.username,
        secret=secret,
        config=dict(credential.config or {}),
        credential_id=str(credential.id),
        owner_id=str(credential.user_id),
    )


def apply_report(credential: RegistryCredential, report: CapabilityReport, *, probed_repository: bool) -> None:
    credential.status = report.status
    if probed_repository:
        credential.can_pull = report.can_pull
        credential.can_push = report.can_push
    credential.last_checked_at = utcnow()
    credential.last_error_code = report.error_code
    log.info(
        "checked registry credential %s host=%s status=%s can_pull=%s can_push=%s",
        credential.id,
        credential.host,
        credential.status,
        credential.can_pull,
        credential.can_push,
    )


def _remember_sample(credential: RegistryCredential, sample_repo: str) -> None:
    config = dict(credential.config or {})
    config["sample_repository"] = sample_repo
    credential.config = config


def stored_sample(credential: RegistryCredential) -> str | None:
    value = (credential.config or {}).get("sample_repository")
    return value if isinstance(value, str) and value else None


async def probe_credential(
    session: AsyncSession,
    credential: RegistryCredential,
    sample_repo: str | None = None,
) -> CapabilityReport:
    try:
        stored = credential.provider or "oci"
        provider = for_host(credential.host) if stored == "oci" else for_host(credential.host, stored)
        provider.validate_config(credential.host, dict(credential.config or {}))
        cred = decrypted(credential)
        report = await provider.check_capabilities(credential.host, cred, sample_repo)
    except CredentialsUnavailable:
        report = CapabilityReport(False, False, False, None, "credentials_unavailable", "auth_failed")
    except UnknownProvider:
        report = CapabilityReport(False, False, False, None, "unknown_provider", "unreachable")
    except ProviderError as exc:
        status = "auth_failed" if exc.code in {"auth_failed", "untrusted_realm"} else "unreachable"
        report = CapabilityReport(False, False, False, None, exc.code, status)
    except SsrfRejected as exc:
        report = CapabilityReport(False, False, False, None, exc.code, "unreachable")
    apply_report(credential, report, probed_repository=sample_repo is not None)
    from empireo_api.metrics import record

    ok = report.reachable and report.status in {"active", "unverified"} and report.error_code is None
    record("check", "success" if ok else "failure", credential.provider)
    if sample_repo:
        _remember_sample(credential, sample_repo)
        await _apply_brain_push(session, credential.id, sample_repo, report.can_push)
    if report.status == "active":
        from empireo_api.registries.sync import reset_poll_schedule

        await reset_poll_schedule(session, credential.id)
    return report


async def probe_linked_brains(session: AsyncSession, credential: RegistryCredential) -> CapabilityReport:
    brains = (await session.execute(select(Brain).where(Brain.external_credential_id == credential.id))).scalars().all()
    if not brains:
        sample = stored_sample(credential)
        return await probe_credential(session, credential, sample)
    pull = False
    push = False
    last = CapabilityReport(False, False, False, None, None, "unverified")
    for brain in brains:
        last = await probe_credential(session, credential, repository_name(brain.repository))
        brain.external_can_push = last.can_push
        pull = pull or last.can_pull
        push = push or last.can_push
    credential.can_pull = pull
    credential.can_push = push
    return last


async def probe_brain(session: AsyncSession, brain: Brain) -> None:
    if brain.provider != "external" or brain.external_credential_id is None:
        brain.external_can_push = False
        return
    credential = await session.get(RegistryCredential, brain.external_credential_id)
    if credential is None:
        brain.external_can_push = False
        return
    report = await probe_credential(session, credential, repository_name(brain.repository))
    brain.external_can_push = report.can_push


async def _apply_brain_push(session: AsyncSession, credential_id: uuid.UUID, sample_repo: str, can_push: bool) -> None:
    brains = (await session.execute(select(Brain).where(Brain.external_credential_id == credential_id))).scalars().all()
    for brain in brains:
        if repository_name(brain.repository) == sample_repo or brain.repository.endswith("/" + sample_repo):
            brain.external_can_push = can_push
