"""/me/ssh-keys: the public keys that turn a fingerprint in a trust root into "@handle"."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import SshKey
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

    @classmethod
    def of(cls, key: SshKey) -> SshKeyOut:
        return cls(
            id=key.id,
            fingerprint=key.fingerprint,
            key_type=key.key_type,
            public_key=key.public_key,
            title=key.title,
            source=key.source,
            created_at=key.created_at,
            verified_at=key.verified_at,
        )


class SshKeyIn(BaseModel):
    public_key: str = Field(min_length=10, max_length=20000)
    title: str | None = Field(default=None, max_length=200)


class ImportIn(BaseModel):
    login: str | None = Field(default=None, max_length=39)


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
        await session.execute(select(SshKey).where(SshKey.fingerprint == parsed.fingerprint))
    ).scalar_one_or_none()
    if existing is not None:
        if existing.user_id == user_id:
            return None
        raise HTTPException(409, {"code": "key_claimed", "message": "that key is registered by another user"})
    key = SshKey(
        user_id=user_id,
        fingerprint=parsed.fingerprint,
        public_key=parsed.line,
        key_type=parsed.key_type,
        title=title or parsed.comment,
        source=source,
    )
    session.add(key)
    return key


@router.get("", response_model=list[SshKeyOut])
async def list_keys(user: CurrentUser, session: DbSession) -> list[SshKeyOut]:
    rows = (
        await session.execute(select(SshKey).where(SshKey.user_id == user.id).order_by(SshKey.created_at))
    ).scalars()
    return [SshKeyOut.of(k) for k in rows]


@router.post("", response_model=SshKeyOut, status_code=201)
async def add_key(body: SshKeyIn, user: CurrentUser, session: DbSession) -> SshKeyOut:
    key = await _add(session, user.id, body.public_key, body.title, "manual")
    if key is None:
        raise HTTPException(409, {"code": "key_exists", "message": "you already registered that key"})
    await session.commit()
    await session.refresh(key)
    return SshKeyOut.of(key)


@router.delete("/{key_id}", status_code=204)
async def delete_key(key_id: uuid.UUID, user: CurrentUser, session: DbSession) -> None:
    key = (
        await session.execute(select(SshKey).where(SshKey.id == key_id, SshKey.user_id == user.id))
    ).scalar_one_or_none()
    if key is None:
        raise HTTPException(404, {"code": "not_found", "message": "no such key"})
    await session.delete(key)
    await session.commit()


@router.post("/import-github", response_model=ImportOut)
async def import_github(body: ImportIn, request: Request, user: CurrentUser, session: DbSession) -> ImportOut:
    login = (body.login or user.github_login or "").strip()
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
    return ImportOut(login=login, added=[SshKeyOut.of(k) for k in added], skipped=skipped)
