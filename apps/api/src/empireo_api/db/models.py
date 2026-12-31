"""The tables of docs/der.md that exist so far.

Phase 3: who the user is (identity lives in Clerk), their SSH keys, their registry tokens. Phase 4: projects and
their members, brains as repositories, and the cheap index of what the registry holds (heads per tag, the snapshot
chain from the history layer, signatures, trust-root keys) plus the registry's push notifications. Installs and
proposals arrive with phases 5 and 7.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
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
    # set before Clerk is asked to delete the identity; still set when nobody knows how that ended (users/service.py)
    closing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    ssh_keys: Mapped[list[SshKey]] = relationship(back_populates="user", cascade="all, delete-orphan")
    tokens: Mapped[list[PersonalAccessToken]] = relationship(back_populates="user", cascade="all, delete-orphan")
    projects: Mapped[list[Project]] = relationship(back_populates="owner", cascade="all, delete-orphan")


class SshKey(Base):
    __tablename__ = "ssh_keys"
    # Anyone may list a public key; only one account can have proved it holds the private half (ssh_keys/proof.py).
    __table_args__ = (
        UniqueConstraint("user_id", "fingerprint", name="uq_ssh_keys_user_id_fingerprint"),
        Index(
            "uq_ssh_keys_verified_fingerprint",
            "fingerprint",
            unique=True,
            postgresql_where=text("verified_at is not null"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))  # "SHA256:<43 chars>", as ssh-keygen -l prints it
    public_key: Mapped[str] = mapped_column(Text)  # "<type> <base64>", comment stripped
    key_type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual | github
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # when its owner signed our message with it; null, it says nothing about who made a signature
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="ssh_keys")


class PersonalAccessToken(Base):
    pair_hash: Mapped[str | None] = mapped_column(String(64))
    pair_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paired_id: Mapped[uuid.UUID | None] = mapped_column()
    __tablename__ = "personal_access_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    client: Mapped[str | None] = mapped_column(String(32))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 hex of the full token
    prefix: Mapped[str] = mapped_column(String(12))  # the part shown in lists
    scopes: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)  # registry:read | registry:write
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="tokens")


# ------------------------------------------------------------------------------------------------ phase 4


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("owner_user_id", "slug", name="uq_projects_owner_slug"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    slug: Mapped[str] = mapped_column(String(100))  # a valid OCI path component, like the handle
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    # Callers explicitly load the relationships their response and access checks use.
    owner: Mapped[User] = relationship(lazy="raise", back_populates="projects")
    members: Mapped[list[ProjectMember]] = relationship(
        lazy="raise", back_populates="project", cascade="all, delete-orphan"
    )
    brains: Mapped[list[Brain]] = relationship(
        lazy="raise", back_populates="project", cascade="all, delete-orphan", order_by="Brain.slug"
    )


class ProjectMember(Base):
    __tablename__ = "project_members"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))  # owner | maintainer | reader
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="members")
    user: Mapped[User] = relationship()


class Brain(Base):
    __tablename__ = "brains"
    __table_args__ = (UniqueConstraint("project_id", "slug", name="uq_brains_project_slug"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    slug: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(String(16), default="private")  # public | private
    provider: Mapped[str] = mapped_column(String(16), default="hosted")  # hosted | external
    # <host>/<handle>/<project>-<brain>; the token scope names it without the host.
    repository: Mapped[str] = mapped_column(String(300), unique=True)
    # where the runtime publishes drafts of this brain; null until the first one
    draft_repository: Mapped[str | None] = mapped_column(String(300), unique=True)
    default_tag: Mapped[str] = mapped_column(String(128), default="latest")
    # who the owner agreed to send scanned pages of drafts to; a different one needs a new yes
    ocr_recipient: Mapped[str | None] = mapped_column(String(300))
    # external brains only: the credential offered to their registry, owned by whoever linked the brain
    external_credential_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("registry_credentials.id", ondelete="SET NULL")
    )
    # verified at link, rotation and manual check: a token may push to one repository and not another
    external_can_push: Mapped[bool] = mapped_column(Boolean, default=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sync_error_code: Mapped[str | None] = mapped_column(String(64))
    webhook_secret_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    # polling: last HEAD validator, backoff, and a durable trigger that survives a failed enqueue
    sync_etag: Mapped[str | None] = mapped_column(String(128))
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    poll_failures: Mapped[int] = mapped_column(Integer, default=0)
    sync_pending: Mapped[bool] = mapped_column(Boolean, default=False)
    sync_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    project: Mapped[Project] = relationship(lazy="raise", back_populates="brains")
    heads: Mapped[list[BrainHead]] = relationship(
        lazy="raise", back_populates="brain", cascade="all, delete-orphan", order_by="BrainHead.tag"
    )
    snapshots: Mapped[list[IndexedSnapshot]] = relationship(cascade="all, delete-orphan")
    signatures: Mapped[list[Signature]] = relationship(cascade="all, delete-orphan")
    trust_root_keys: Mapped[list[TrustRootKey]] = relationship(cascade="all, delete-orphan")


class BrainHead(Base):
    """What a tag points at, read from the registry without installing anything."""

    __tablename__ = "brain_heads"

    brain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brains.id", ondelete="CASCADE"), primary_key=True)
    tag: Mapped[str] = mapped_column(String(128), primary_key=True)
    manifest_digest: Mapped[str] = mapped_column(String(80))
    snapshot_digest: Mapped[str] = mapped_column(String(80))
    branch: Mapped[str | None] = mapped_column(String(128))  # main | <name> | null for a release tag
    protocol_version: Mapped[int | None] = mapped_column(Integer)
    schema_versions: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    trust_root_digest: Mapped[str | None] = mapped_column(String(80))
    module_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict
    )  # kind -> {block_count, size, root, ...}
    history_count: Mapped[int | None] = mapped_column(Integer)
    signature_refs: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    authenticity: Mapped[str] = mapped_column(String(16), default="unknown")  # the index's verdict on the head
    signers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    resolved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    pushed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    brain: Mapped[Brain] = relationship(back_populates="heads")


class BrainFootprint(Base):
    """What a hosted brain's tags reach in the registry, as last counted (brains/footprint.py)."""

    __tablename__ = "brain_footprints"

    brain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brains.id", ondelete="CASCADE"), primary_key=True)
    blobs: Mapped[dict[str, int]] = mapped_column(JSONB)  # digest -> bytes
    branches: Mapped[int] = mapped_column(Integer)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IndexedSnapshot(Base):
    """One snapshot document of a brain's history, as the history layer or an install reported it."""

    __tablename__ = "snapshots"

    brain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brains.id", ondelete="CASCADE"), primary_key=True)
    digest: Mapped[str] = mapped_column(String(80), primary_key=True)
    parents: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )  # declared by the writer, never normative
    labels: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    trust_root_digest: Mapped[str | None] = mapped_column(String(80))
    block_count: Mapped[int] = mapped_column(Integer, default=0)
    modules: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    actors: Mapped[list[Any] | None] = mapped_column(JSONB)
    authenticity: Mapped[str] = mapped_column(String(16), default="unknown")
    authorized: Mapped[bool | None] = mapped_column(Boolean)
    integrity: Mapped[bool | None] = mapped_column(Boolean)
    source: Mapped[str] = mapped_column(String(16), default="history_layer")  # history_layer | runtime
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Signature(Base):
    __tablename__ = "signatures"

    brain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brains.id", ondelete="CASCADE"), primary_key=True)
    referrer_digest: Mapped[str] = mapped_column(String(80), primary_key=True)
    snapshot_digest: Mapped[str] = mapped_column(String(80), index=True)
    key_fingerprint: Mapped[str] = mapped_column(String(64))
    scopes: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    record_digest: Mapped[str] = mapped_column(String(80))
    outcome: Mapped[str | None] = mapped_column(String(32))  # valid | invalid | <reason>
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TrustRootKey(Base):
    __tablename__ = "trust_root_keys"

    brain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brains.id", ondelete="CASCADE"), primary_key=True)
    snapshot_digest: Mapped[str] = mapped_column(String(80), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    public_key: Mapped[str] = mapped_column(Text)
    subject: Mapped[str | None] = mapped_column(String(320))
    scopes: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    since: Mapped[int] = mapped_column(Integer)
    retired_from: Mapped[int | None] = mapped_column(Integer)
    compromised_from: Mapped[str | None] = mapped_column(String(80))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class RepositoryName(Base):
    """A name the hosted registry has given out. It outlives its brain and is never given out again: what others
    pulled or signed still says it, and `a-b` + `c` spells the same name as `a` + `b-c`."""

    __tablename__ = "repository_names"

    name: Mapped[str] = mapped_column(String(300), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # its brain was deleted, and then its tags in the registry were (brains/removal.py)
    gone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    emptied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RegistryPause(Base):
    """One row at most: who collects the registry's garbage, and until when what writes to it is refused."""

    __tablename__ = "registry_pause"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    holder: Mapped[str] = mapped_column(String(64))
    until: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RegistryEvent(Base):
    __tablename__ = "registry_events"
    __table_args__ = (
        Index(
            "ix_registry_events_unprocessed_repository",
            "repository",
            postgresql_where=text("processed_at IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(80), primary_key=True)  # the registry's event id
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    action: Mapped[str] = mapped_column(String(16))
    repository: Mapped[str] = mapped_column(String(300), index=True)
    tag: Mapped[str | None] = mapped_column(String(128))
    digest: Mapped[str | None] = mapped_column(String(80))
    media_type: Mapped[str | None] = mapped_column(String(200))
    actor: Mapped[str | None] = mapped_column(String(200))
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


# ------------------------------------------------------------------------------------------------ phase 5


class BrainInstall(Base):
    """A brain pulled into the cache, keyed by the manifest digest it was resolved to. The deep reader works here."""

    __tablename__ = "brain_installs"

    manifest_digest: Mapped[str] = mapped_column(String(80), primary_key=True)
    repository: Mapped[str] = mapped_column(String(300), index=True)
    tag: Mapped[str] = mapped_column(String(128))
    path: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(16), default="planned")  # planned | installing | ready | failed | evicted
    snapshot_digest: Mapped[str | None] = mapped_column(String(80))
    fetch_bytes: Mapped[int | None] = mapped_column(BigInteger)
    disk_bytes: Mapped[int | None] = mapped_column(BigInteger)
    block_count: Mapped[int | None] = mapped_column(Integer)
    integrity: Mapped[bool | None] = mapped_column(Boolean)
    roots: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    authenticity: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    attribution: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    signature_refs: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ------------------------------------------------------------------------------------------------ phase 6


class RegistryCredential(Base):
    """A credential for a registry empireo does not operate, stored encrypted and offered only to the host it
    was saved for. Capabilities are verified, never assumed."""

    __tablename__ = "registry_credentials"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    host: Mapped[str] = mapped_column(String(253))  # docker.io, ghcr.io, or a custom public HTTPS host
    username: Mapped[str] = mapped_column(String(200))
    token_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    label: Mapped[str | None] = mapped_column(String(100))
    provider: Mapped[str] = mapped_column(String(32), default="oci")
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)  # non-secret provider metadata
    status: Mapped[str] = mapped_column(String(16), default="unverified")  # unverified|active|auth_failed|unreachable
    can_pull: Mapped[bool] = mapped_column(Boolean, default=False)
    can_push: Mapped[bool] = mapped_column(Boolean, default=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ------------------------------------------------------------------------------------------------ phase 7


class Proposal(Base):
    """A knowledge pull request: a snapshot offered from another repository against a brain's branch. empireo
    plans the reconciliation and shows it; the merge happens in the maintainer's CLI, and the proposal closes
    itself when the target's history contains the offered snapshot."""

    __tablename__ = "proposals"
    __table_args__ = (UniqueConstraint("target_brain_id", "number", name="uq_proposals_brain_number"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    number: Mapped[int] = mapped_column(Integer)
    target_brain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brains.id", ondelete="CASCADE"), index=True)
    target_branch: Mapped[str] = mapped_column(String(128), default="main")
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    planning_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    plan_attempt: Mapped[uuid.UUID | None] = mapped_column()
    external_at_open: Mapped[bool] = mapped_column(Boolean, default=False)
    source_brain_id: Mapped[uuid.UUID | None] = mapped_column()  # retain identity even after deletion
    source_repository: Mapped[str] = mapped_column(String(300))
    source_tag: Mapped[str] = mapped_column(String(128), default="latest")
    source_snapshot_digest: Mapped[str | None] = mapped_column(String(80))
    source_manifest_digest: Mapped[str | None] = mapped_column(String(80))
    target_head_digest_at_plan: Mapped[str | None] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(
        String(16), default="open"
    )  # open | planning | planned | blocked | merged | closed | failed
    ancestor_digest: Mapped[str | None] = mapped_column(String(80))
    plan_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    plan: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    authenticity: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # stance OFFERED
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    opened_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    planned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    merged_snapshot_digest: Mapped[str | None] = mapped_column(String(80))


class ClosedAccount(Base):
    """An account that was closed. Its Clerk id keeps a late webhook or a leftover session from bringing it back; its
    handle goes to nobody else, because repositories and trust roots still name it."""

    __tablename__ = "closed_accounts"
    clerk_user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    handle: Mapped[str | None] = mapped_column(String(39), unique=True)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # the account's id while its customer at Polar is still to be deleted (settle_customers); null once it is
    polar_customer: Mapped[uuid.UUID | None] = mapped_column()


class UsageEvent(Base):
    __tablename__ = "usage_events"
    __table_args__ = (Index("ix_usage_events_user_id_occurred_at", "user_id", "occurred_at"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    # null once the account is closed: what was measured stays, whose it was does not
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(64))
    quantity: Mapped[int] = mapped_column(BigInteger)
    details: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    external_id: Mapped[str] = mapped_column(String(256), unique=True)
    dedupe: Mapped[str | None] = mapped_column(String(128), unique=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Entitlement(Base):
    __tablename__ = "entitlements"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    plan: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(16))
    capabilities: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class Subscription(Base):
    """What Polar last said about an account's subscription. It outlives the subscription: whoever paid once still has
    invoices to see. No card, price or address is kept here."""

    __tablename__ = "subscriptions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    polar_id: Mapped[str] = mapped_column(String(64), unique=True)
    plan: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # it has the price of storage over the plan: one from before that price does not (users/polar_catalogue.py)
    metered: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # when Polar sent the last event applied: an older one that arrives late is left out
    event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BillingEvent(Base):
    """A webhook of Polar's already applied, by its id."""

    __tablename__ = "billing_events"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RuntimeJob(Base):
    """Private mapping from a platform job to its pinned ingestion request."""

    __tablename__ = "runtime_jobs"
    mcp_request: Mapped[str | None] = mapped_column(String(64), unique=True)
    mcp_source: Mapped[uuid.UUID | None] = mapped_column()
    mcp_actor: Mapped[str | None] = mapped_column(String(64))

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    brain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brains.id", ondelete="CASCADE"))
    upstream_id: Mapped[uuid.UUID | None] = mapped_column(unique=True)
    recover_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submission_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    request_hash: Mapped[str | None] = mapped_column(String(64))
    # config.ingest.ocr as first sent: a retry must repeat the same request
    ocr: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    tag: Mapped[str] = mapped_column(String(128))
    manifest_digest: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DraftSource(Base):
    """Immutable document staged for one account and brain."""

    __tablename__ = "draft_sources"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    brain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brains.id", ondelete="CASCADE"))
    media_type: Mapped[str] = mapped_column(String(128))
    digest: Mapped[str] = mapped_column(String(71))
    bucket: Mapped[str] = mapped_column(String(63))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class PublicationFence(Base):
    """Registry writes outlive user, job and project deletion."""

    __tablename__ = "publication_fences"
    request_id: Mapped[uuid.UUID] = mapped_column()
    repository: Mapped[str] = mapped_column(String(300), primary_key=True)
    tag: Mapped[str] = mapped_column(String(128))
    draft_digest: Mapped[str] = mapped_column(String(71))


class SigningRequest(Base):
    """One review of the immutable result of a runtime job."""

    __tablename__ = "signing_requests"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runtime_jobs.id", ondelete="CASCADE"), unique=True)
    repository: Mapped[str] = mapped_column(String(300))
    draft_digest: Mapped[str] = mapped_column(String(71))
    snapshot: Mapped[str] = mapped_column(String(71))
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmation: Mapped[str] = mapped_column(String(16), server_default="passkey")
    nonce_hash: Mapped[str | None] = mapped_column(String(64))
    challenge_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    signature: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(64))
    __table_args__ = (
        Index("uq_publishing_repo", "repository", unique=True, postgresql_where=text("status = 'publishing'")),
    )


class SigningCredential(Base):
    __tablename__ = "signing_credentials"
    credential: Mapped[str] = mapped_column(Text, primary_key=True)
    key_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ssh_keys.id", ondelete="CASCADE"))
    origin: Mapped[str] = mapped_column(Text)
    salt: Mapped[str] = mapped_column(Text)
    material: Mapped[bytes] = mapped_column(LargeBinary)
    user_handle: Mapped[uuid.UUID] = mapped_column(default=new_id, unique=True)
    counter: Mapped[int] = mapped_column(BigInteger)


class PasskeyTicket(Base):
    __tablename__ = "passkey_tickets"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    origin: Mapped[str] = mapped_column(Text)
    intent: Mapped[dict[str, Any]] = mapped_column(JSONB)
    challenge: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    credential: Mapped[str | None] = mapped_column(Text)
    registration: Mapped[bytes | None] = mapped_column(LargeBinary)
    counter: Mapped[int | None] = mapped_column(BigInteger)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consumed: Mapped[str | None] = mapped_column(Text)


class PasskeyConfirmation(Base):
    __tablename__ = "passkey_confirmations"
    ticket: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    origin: Mapped[str] = mapped_column(Text)
    purpose: Mapped[str] = mapped_column(String(16))
    record_digest: Mapped[str] = mapped_column(String(71), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    snapshot: Mapped[str] = mapped_column(String(71))
    credential: Mapped[str] = mapped_column(Text)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DraftRetention(Base):
    """Keep cleanup independent of account deletion. Brain deletion removes the whole repository."""

    __tablename__ = "draft_retention"
    job_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    brain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brains.id", ondelete="CASCADE"))
    upstream_id: Mapped[uuid.UUID] = mapped_column(unique=True)
    repository: Mapped[str] = mapped_column(String(300))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    next_attempt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class MirrorRetention(Base):
    """A mirrored external head is recorded before it is written, whether or not a draft follows."""

    __tablename__ = "mirror_retention"
    brain_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brains.id", ondelete="CASCADE"), primary_key=True)
    repository: Mapped[str] = mapped_column(String(300))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    next_attempt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
