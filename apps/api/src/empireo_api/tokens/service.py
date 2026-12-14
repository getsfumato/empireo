"""Personal access tokens: what the vitruvio CLI presents to the registry as a password.

A token is shown once. Only its SHA-256 is stored; the first characters after the marker are kept as a prefix so a
list can tell tokens apart. `verify_basic` is what the registry token server (phase 4) calls.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import PersonalAccessToken, User
from empireo_api.db.base import utcnow

MARKER = "empireo_pat_"
SCOPES = frozenset({"registry:read", "registry:write"})


@dataclass(frozen=True)
class Minted:
    plain: str
    prefix: str
    token_hash: str


def hash_token(plain: str) -> str:
    return hashlib.sha256(plain.encode("ascii")).hexdigest()


def mint() -> Minted:
    secret = secrets.token_urlsafe(32)
    plain = MARKER + secret
    return Minted(plain=plain, prefix=secret[:8], token_hash=hash_token(plain))


def is_live(token: PersonalAccessToken, now: datetime | None = None) -> bool:
    now = now or utcnow()
    if token.revoked_at is not None:
        return False
    return not (token.expires_at is not None and token.expires_at <= now)


async def verify_basic(session: AsyncSession, username: str, password: str) -> tuple[User, PersonalAccessToken] | None:
    """Basic auth as the registry sends it: handle + token. Returns the pair when they match and the token lives."""
    if not password.startswith(MARKER):
        return None
    row = (
        await session.execute(
            select(PersonalAccessToken, User)
            .join(User, User.id == PersonalAccessToken.user_id)
            .where(PersonalAccessToken.token_hash == hash_token(password))
        )
    ).first()
    if row is None:
        return None
    token, user = row
    if user.handle != username.strip().lower() or not is_live(token):
        return None
    token.last_used_at = utcnow()
    await session.commit()
    return user, token


async def verify_api(session: AsyncSession, plain: str) -> tuple[User, PersonalAccessToken] | None:
    if not plain.startswith(MARKER) or not plain.isascii():
        return None
    row = (
        await session.execute(
            select(PersonalAccessToken, User)
            .join(User, User.id == PersonalAccessToken.user_id)
            .where(PersonalAccessToken.token_hash == hash_token(plain))
        )
    ).first()
    if row is None:
        return None
    token, user = row
    if not is_live(token) or "api:write" not in token.scopes:
        return None
    token.last_used_at = utcnow()
    await session.commit()
    return user, token
