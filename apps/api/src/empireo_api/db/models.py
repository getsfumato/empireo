"""Tables of phase 3: who the user is (identity lives in Clerk), their SSH keys, their registry tokens.

The remaining tables of docs/der.md (projects, brains, heads, snapshots, signatures, proposals, registry events)
arrive with the phases that read and write them.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from empireo_api.db.base import Base, new_id, utcnow


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    clerk_user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # Lowercase, a valid OCI path component. Null until onboarding confirms it.
    handle: Mapped[str | None] = mapped_column(String(39), unique=True)
    email: Mapped[str | None] = mapped_column(String(320))
    display_name: Mapped[str | None] = mapped_column(String(200))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    github_login: Mapped[str | None] = mapped_column(String(39))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    ssh_keys: Mapped[list[SshKey]] = relationship(back_populates="user", cascade="all, delete-orphan")
    tokens: Mapped[list[PersonalAccessToken]] = relationship(back_populates="user", cascade="all, delete-orphan")


class SshKey(Base):
    __tablename__ = "ssh_keys"
    __table_args__ = (UniqueConstraint("fingerprint", name="uq_ssh_keys_fingerprint"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))  # "SHA256:<43 chars>", as ssh-keygen -l prints it
    public_key: Mapped[str] = mapped_column(Text)  # "<type> <base64>", comment stripped
    key_type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual | github
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="ssh_keys")


class PersonalAccessToken(Base):
    __tablename__ = "personal_access_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 hex of the full token
    prefix: Mapped[str] = mapped_column(String(12))  # the part shown in lists
    scopes: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)  # registry:read | registry:write
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="tokens")
