"""/me/registry-credentials: tokens for registries empireo does not operate. The token is never returned."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import Brain, RegistryCredential
from empireo_api.registries.crypto import CredentialsUnavailable, encrypt
from empireo_api.registries.hosts import normalize_external_host
from empireo_api.registries.providers import UnknownProvider, get, registered
from empireo_api.registries.providers.oci import ProviderError
from empireo_api.registries.service import guard_host, parse_sample_repository, probe_credential, probe_linked_brains
from empireo_api.registries.ssrf import SsrfRejected

router = APIRouter(prefix="/me/registry-credentials", tags=["registries"])


class CredentialOut(BaseModel):
    id: uuid.UUID
    host: str
    username: str
    label: str | None
    created_at: datetime
    last_used_at: datetime | None
    brains: int  # how many linked brains use it
    provider: str = "oci"
    config: dict[str, Any] = Field(default_factory=dict)
    status: str = "unverified"
    can_pull: bool = False
    can_push: bool = False
    last_checked_at: datetime | None = None
    last_error_code: str | None = None

    @classmethod
    def of(cls, c: RegistryCredential, brains: int = 0) -> CredentialOut:
        return cls(
            id=c.id,
            host=c.host,
            username=c.username,
            label=c.label,
            created_at=c.created_at,
            last_used_at=c.last_used_at,
            brains=brains,
            provider=c.provider,
            config=dict(c.config or {}),
            status=c.status,
            can_pull=c.can_pull,
            can_push=c.can_push,
            last_checked_at=c.last_checked_at,
            last_error_code=c.last_error_code,
        )


class CredentialIn(BaseModel):
    host: str = Field(min_length=1, max_length=253)
    username: str = Field(min_length=1, max_length=200)
    token: str = Field(min_length=1, max_length=4000)
    label: str | None = Field(default=None, max_length=100)
    provider: str = Field(default="oci", min_length=1, max_length=32)
    config: dict[str, Any] = Field(default_factory=dict)
    repository: str | None = Field(default=None, max_length=300)


class CredentialPatch(BaseModel):
    username: str | None = Field(default=None, min_length=1, max_length=200)
    token: str | None = Field(default=None, min_length=1, max_length=4000)
    label: str | None = Field(default=None, max_length=100)
    repository: str | None = Field(default=None, max_length=300)


class CheckIn(BaseModel):
    repository: str | None = Field(default=None, max_length=300)


class RegistryOptionsOut(BaseModel):
    """Operator flags the registries page needs. Secrets never travel here."""

    providers: list[str]
    allowed_hosts: list[str]
    allow_custom_hosts: bool
    external_runtime_enabled: bool


def normalize_host(host: str) -> str:
    try:
        return normalize_external_host(host)
    except SsrfRejected as exc:
        detail: dict[str, Any] = {"code": exc.code, "message": exc.message}
        if exc.code == "host_not_allowed":
            from empireo_api.settings import settings

            detail["allowed"] = settings.external_registry_hosts
        raise HTTPException(422, detail) from exc


async def _owned(session: DbSession, user_id: uuid.UUID, credential_id: uuid.UUID) -> RegistryCredential:
    row = (
        await session.execute(
            select(RegistryCredential).where(
                RegistryCredential.id == credential_id, RegistryCredential.user_id == user_id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, {"code": "not_found", "message": "no such credential"})
    return row


async def _brain_count(session: DbSession, credential_id: uuid.UUID) -> int:
    usage = await session.execute(select(Brain.id).where(Brain.external_credential_id == credential_id))
    return len(usage.all())


def _sample_or_422(repository: str | None, host: str) -> str | None:
    if not repository:
        return None
    try:
        return parse_sample_repository(repository, host)
    except ProviderError as exc:
        raise HTTPException(422, {"code": exc.code, "message": exc.message}) from exc


def _provider_or_422(provider_id: str, host: str, config: dict[str, Any]):
    try:
        provider = get(provider_id)
    except UnknownProvider as exc:
        raise HTTPException(
            422, {"code": "unknown_provider", "message": f"{provider_id} is not a registered provider"}
        ) from exc
    try:
        provider.validate_config(host, config)
    except ProviderError as exc:
        raise HTTPException(422, {"code": exc.code, "message": exc.message}) from exc
    return provider


@router.get("/options", response_model=RegistryOptionsOut)
async def registry_options(user: CurrentUser) -> RegistryOptionsOut:
    from empireo_api.settings import settings

    return RegistryOptionsOut(
        providers=list(registered()),
        allowed_hosts=list(settings.external_registry_hosts),
        allow_custom_hosts=settings.allow_custom_external_registries,
        external_runtime_enabled=settings.external_runtime_enabled,
    )


@router.get("", response_model=list[CredentialOut])
async def list_credentials(user: CurrentUser, session: DbSession) -> list[CredentialOut]:
    rows = (
        (
            await session.execute(
                select(RegistryCredential)
                .where(RegistryCredential.user_id == user.id)
                .order_by(RegistryCredential.created_at)
            )
        )
        .scalars()
        .all()
    )
    counts: dict[uuid.UUID, int] = {}
    if rows:
        usage = await session.execute(
            select(Brain.external_credential_id).where(Brain.external_credential_id.in_([r.id for r in rows]))
        )
        for (cid,) in usage:
            if cid is not None:
                counts[cid] = counts.get(cid, 0) + 1
    return [CredentialOut.of(r, counts.get(r.id, 0)) for r in rows]


@router.post("", response_model=CredentialOut, status_code=201)
async def add_credential(body: CredentialIn, user: CurrentUser, session: DbSession) -> CredentialOut:
    host = normalize_host(body.host)
    _provider_or_422(body.provider, host, body.config)
    try:
        await guard_host(host)
    except SsrfRejected as exc:
        raise HTTPException(422, {"code": exc.code, "message": exc.message}) from exc
    try:
        ciphertext = encrypt(body.token.strip())
    except CredentialsUnavailable as exc:
        raise HTTPException(503, {"code": "credentials_unavailable", "message": str(exc)}) from exc
    row = RegistryCredential(
        user_id=user.id,
        host=host,
        username=body.username.strip(),
        token_ciphertext=ciphertext,
        label=body.label,
        provider=body.provider,
        config=body.config,
    )
    session.add(row)
    await session.flush()
    sample = _sample_or_422(body.repository, host)
    await probe_credential(session, row, sample)
    await session.commit()
    await session.refresh(row)
    return CredentialOut.of(row)


@router.patch("/{credential_id}", response_model=CredentialOut)
async def rotate_credential(
    credential_id: uuid.UUID, body: CredentialPatch, user: CurrentUser, session: DbSession
) -> CredentialOut:
    row = await _owned(session, user.id, credential_id)
    if body.username is not None:
        row.username = body.username.strip()
    if body.label is not None:
        row.label = body.label
    if body.token is not None:
        try:
            row.token_ciphertext = encrypt(body.token.strip())
        except CredentialsUnavailable as exc:
            raise HTTPException(503, {"code": "credentials_unavailable", "message": str(exc)}) from exc
    if body.token is not None or body.username is not None or body.repository is not None:
        from empireo_api.registries.providers.ecr import invalidate_credential_cache

        invalidate_credential_cache(str(row.id))
        sample = _sample_or_422(body.repository, row.host)
        if sample:
            await probe_credential(session, row, sample)
        else:
            await probe_linked_brains(session, row)
    await session.commit()
    await session.refresh(row)
    return CredentialOut.of(row, await _brain_count(session, row.id))


@router.post("/{credential_id}/check", response_model=CredentialOut)
async def check_credential(
    credential_id: uuid.UUID, user: CurrentUser, session: DbSession, body: CheckIn | None = None
) -> CredentialOut:
    row = await _owned(session, user.id, credential_id)
    sample = _sample_or_422(body.repository if body else None, row.host)
    if sample:
        await probe_credential(session, row, sample)
    else:
        await probe_linked_brains(session, row)
    await session.commit()
    await session.refresh(row)
    return CredentialOut.of(row, await _brain_count(session, row.id))


@router.delete("/{credential_id}", status_code=204)
async def delete_credential(
    credential_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    force: bool = Query(default=False),
) -> None:
    row = await _owned(session, user.id, credential_id)
    used = await _brain_count(session, row.id)
    if used and not force:
        raise HTTPException(
            409,
            {
                "code": "credential_in_use",
                "message": "that credential is attached to a linked brain; pass force=true to delete it",
                "brains": used,
            },
        )
    from empireo_api.registries.providers.ecr import invalidate_credential_cache

    invalidate_credential_cache(str(row.id))
    await session.delete(row)  # brains that used it fall back to anonymous reads (ON DELETE SET NULL)
    await session.commit()
