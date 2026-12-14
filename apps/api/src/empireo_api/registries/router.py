"""/me/registry-credentials: read tokens for registries empireo does not operate. The token is never returned."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import Brain, RegistryCredential
from empireo_api.registries.crypto import CredentialsUnavailable, encrypt
from empireo_api.settings import settings

router = APIRouter(prefix="/me/registry-credentials", tags=["registries"])


class CredentialOut(BaseModel):
    id: uuid.UUID
    host: str
    username: str
    label: str | None
    created_at: datetime
    last_used_at: datetime | None
    brains: int  # how many linked brains use it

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
        )


class CredentialIn(BaseModel):
    host: str = Field(min_length=1, max_length=253)
    username: str = Field(min_length=1, max_length=200)
    token: str = Field(min_length=1, max_length=4000)
    label: str | None = Field(default=None, max_length=100)


def normalize_host(host: str) -> str:
    h = host.strip().lower()
    if h in ("registry-1.docker.io", "index.docker.io", "hub.docker.com"):
        h = "docker.io"
    if h not in settings.external_registry_hosts:
        raise HTTPException(
            422,
            {
                "code": "host_not_allowed",
                "message": f"{h} is not an allowed external registry",
                "allowed": settings.external_registry_hosts,
            },
        )
    return h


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
    try:
        ciphertext = encrypt(body.token.strip())
    except CredentialsUnavailable as exc:
        raise HTTPException(503, {"code": "credentials_unavailable", "message": str(exc)}) from exc
    row = RegistryCredential(
        user_id=user.id, host=host, username=body.username.strip(), token_ciphertext=ciphertext, label=body.label
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return CredentialOut.of(row)


@router.delete("/{credential_id}", status_code=204)
async def delete_credential(credential_id: uuid.UUID, user: CurrentUser, session: DbSession) -> None:
    row = (
        await session.execute(
            select(RegistryCredential).where(
                RegistryCredential.id == credential_id, RegistryCredential.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, {"code": "not_found", "message": "no such credential"})
    await session.delete(row)  # brains that used it fall back to anonymous reads (ON DELETE SET NULL)
    await session.commit()
