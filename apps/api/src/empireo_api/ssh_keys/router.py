"""/me/ssh-keys: the public keys that turn a fingerprint in a trust root into "@handle", once proved."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import SshKey, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import SigningCredential
from empireo_api.ssh_keys import proof
from empireo_api.ssh_keys.fingerprint import parse_public_key

router = APIRouter(prefix="/me/ssh-keys", tags=["ssh-keys"])


class SshKeyOut(BaseModel):
    id: uuid.UUID
    fingerprint: str
    key_type: str
    public_key: str
    title: str | None
    source: str
    created_at: datetime
    verified_at: datetime | None
    # what to run to prove the key is yours; null once proved, or when its type cannot be checked
    proof_command: str | None
    passkey_bound: bool = False

    @classmethod
    def of(cls, key: SshKey, user: User) -> SshKeyOut:
        provable = key.verified_at is None and key.key_type == proof.VERIFIABLE
        return cls(
            id=key.id,
            fingerprint=key.fingerprint,
            key_type=key.key_type,
            public_key=key.public_key,
            title=key.title,
            source=key.source,
            created_at=key.created_at,
            verified_at=key.verified_at,
            proof_command=proof.command(key, user.handle) if provable and user.handle else None,
        )


class SshKeyIn(BaseModel):
    public_key: str = Field(min_length=10, max_length=20000)
    title: str | None = Field(default=None, max_length=200)


class ProofIn(BaseModel):
    signature: str = Field(min_length=10, max_length=8192)


class ImportOut(BaseModel):
    login: str
    added: list[SshKeyOut]
    skipped: int


async def fetch_github_keys(login: str) -> str:
    async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
        response = await client.get(f"https://github.com/{login}.keys")
    if response.status_code == 404:
        raise HTTPException(404, {"code": "github_user", "message": f"no GitHub user {login}"})
    response.raise_for_status()
    return response.text


async def _add(session: Any, user_id: uuid.UUID, line: str, title: str | None, source: str) -> SshKey | None:
    try:
        parsed = parse_public_key(line)
    except ValueError as exc:
        raise HTTPException(422, {"code": "invalid_key", "message": str(exc)}) from exc
    existing = (
        await session.execute(
            select(SshKey.id).where(SshKey.user_id == user_id, SshKey.fingerprint == parsed.fingerprint)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return None
    key = SshKey(
        user_id=user_id,
        fingerprint=parsed.fingerprint,
        public_key=parsed.line,
        key_type=parsed.key_type,
        title=title or parsed.comment,
        source=source,
    )
    try:
        async with session.begin_nested():
            session.add(key)
    except IntegrityError:
        return None  # added by another request a moment ago
    return key


@router.get("", response_model=list[SshKeyOut])
async def list_keys(user: CurrentUser, session: DbSession) -> list[SshKeyOut]:
    rows = (
        await session.execute(select(SshKey).where(SshKey.user_id == user.id).order_by(SshKey.created_at))
    ).scalars()
    bound = set(await session.scalars(select(SigningCredential.key_id).join(SshKey).where(SshKey.user_id == user.id)))
    return [SshKeyOut.of(k, user).model_copy(update={"passkey_bound": k.id in bound}) for k in rows]


@router.post("", response_model=SshKeyOut, status_code=201)
async def add_key(body: SshKeyIn, user: CurrentUser, session: DbSession) -> SshKeyOut:
    key = await _add(session, user.id, body.public_key, body.title, "manual")
    if key is None:
        raise HTTPException(409, {"code": "key_exists", "message": "you already registered that key"})
    await session.commit()
    await session.refresh(key)
    return SshKeyOut.of(key, user)


@router.post("/{key_id}/verify", response_model=SshKeyOut)
async def verify_key(key_id: uuid.UUID, body: ProofIn, user: CurrentUser, session: DbSession) -> SshKeyOut:
    """Take the key's signature over its challenge. From here on, what it signed reads as this account's."""
    key = (
        await session.execute(select(SshKey).where(SshKey.id == key_id, SshKey.user_id == user.id).with_for_update())
    ).scalar_one_or_none()
    if key is None:
        raise HTTPException(404, {"code": "not_found", "message": "no such key"})
    if key.verified_at is not None:
        return SshKeyOut.of(key, user)
    if user.handle is None:
        raise HTTPException(409, {"code": "no_handle", "message": "choose a handle first"})
    if key.key_type != proof.VERIFIABLE:
        raise HTTPException(422, {"code": "proof_unsupported", "message": f"only {proof.VERIFIABLE} can be checked"})
    try:
        proof.check(key, user.handle, body.signature)
    except proof.ProofError as exc:
        raise HTTPException(422, {"code": exc.code, "message": str(exc)}) from exc
    key.verified_at = utcnow()
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            409, {"code": "key_claimed", "message": "another account proved it holds that key"}
        ) from exc
    await proof.attribute(session, key.fingerprint, user.id)
    await session.commit()
    await session.refresh(key)
    return SshKeyOut.of(key, user)


@router.delete("/{key_id}", status_code=204)
async def delete_key(
    key_id: uuid.UUID, user: CurrentUser, session: DbSession, destroy_passkeys: str | None = None
) -> None:
    key = (
        await session.execute(select(SshKey).where(SshKey.id == key_id, SshKey.user_id == user.id).with_for_update())
    ).scalar_one_or_none()
    if key is None:
        raise HTTPException(404, {"code": "not_found", "message": "no such key"})
    if destroy_passkeys != key.fingerprint and await session.scalar(
        select(SigningCredential.key_id).where(SigningCredential.key_id == key.id).limit(1)
    ):
        raise HTTPException(
            409, {"code": "passkey_bound", "message": "Removing this key destroys passkey access. Refresh your keys."}
        )
    if key.verified_at is not None:
        await proof.attribute(session, key.fingerprint, None)
    await session.delete(key)
    await session.commit()


@router.post("/import-github", response_model=ImportOut)
async def import_github(request: Request, user: CurrentUser, session: DbSession) -> ImportOut:
    """List the keys GitHub publishes for the account the caller signs in with. No other login can be asked for."""
    login = (user.github_login or "").strip()
    if not login:
        raise HTTPException(422, {"code": "no_login", "message": "no GitHub login to import from"})
    fetcher = getattr(request.app.state, "github_keys_fetcher", fetch_github_keys)
    text = await fetcher(login)
    added: list[SshKey] = []
    skipped = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        key = await _add(session, user.id, line, f"github:{login}", "github")
        if key is None:
            skipped += 1
        else:
            added.append(key)
    await session.commit()
    for key in added:
        await session.refresh(key)
    return ImportOut(login=login, added=[SshKeyOut.of(k, user) for k in added], skipped=skipped)
