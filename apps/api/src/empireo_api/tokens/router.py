"""/me/tokens: mint, list and revoke personal access tokens."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import PersonalAccessToken
from empireo_api.db.base import utcnow
from empireo_api.tokens.service import SCOPES, is_live, mint

router = APIRouter(prefix="/me/tokens", tags=["tokens"])


class TokenOut(BaseModel):
    id: uuid.UUID
    name: str
    client: str | None
    prefix: str
    scopes: list[str]
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    live: bool

    @classmethod
    def of(cls, t: PersonalAccessToken) -> TokenOut:
        return cls(
            id=t.id,
            name=t.name,
            client=t.client,
            prefix=t.prefix,
            scopes=list(t.scopes or []),
            created_at=t.created_at,
            expires_at=t.expires_at,
            last_used_at=t.last_used_at,
            revoked_at=t.revoked_at,
            live=is_live(t),
        )


class TokenMinted(TokenOut):
    token: str  # shown once


class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    scopes: list[str] = Field(default_factory=lambda: ["registry:read", "registry:write"])
    expires_in_days: int | None = Field(default=90, ge=1, le=366)


@router.get("", response_model=list[TokenOut])
async def list_tokens(user: CurrentUser, session: DbSession) -> list[TokenOut]:
    rows = (
        await session.execute(
            select(PersonalAccessToken)
            .where(PersonalAccessToken.user_id == user.id)
            .order_by(PersonalAccessToken.created_at)
        )
    ).scalars()
    return [TokenOut.of(t) for t in rows]


@router.post("", response_model=TokenMinted, status_code=201)
async def create_token(body: TokenIn, user: CurrentUser, session: DbSession) -> TokenMinted:
    unknown = sorted(set(body.scopes) - SCOPES)
    if unknown:
        raise HTTPException(422, {"code": "bad_scope", "message": f"unknown scopes: {', '.join(unknown)}"})
    if user.handle is None:
        raise HTTPException(409, {"code": "no_handle", "message": "choose a handle before minting registry tokens"})
    minted = mint()
    token = PersonalAccessToken(
        user_id=user.id,
        name=body.name.strip(),
        token_hash=minted.token_hash,
        prefix=minted.prefix,
        scopes=sorted(set(body.scopes)),
        expires_at=(utcnow() + timedelta(days=body.expires_in_days)) if body.expires_in_days else None,
    )
    session.add(token)
    await session.commit()
    await session.refresh(token)
    return TokenMinted(**TokenOut.of(token).model_dump(), token=minted.plain)


@router.delete("/{token_id}", status_code=204)
async def revoke_token(token_id: uuid.UUID, user: CurrentUser, session: DbSession) -> None:
    token = (
        await session.execute(
            select(PersonalAccessToken).where(
                PersonalAccessToken.id == token_id, PersonalAccessToken.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if token is None:
        raise HTTPException(404, {"code": "not_found", "message": "no such token"})
    if token.revoked_at is None:
        token.revoked_at = utcnow()
        await session.commit()
