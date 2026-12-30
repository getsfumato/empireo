from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


class ProjectIn(BaseModel):
    slug: str = Field(min_length=1, max_length=100)
    name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class ProjectPatch(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class MemberIn(BaseModel):
    handle: str = Field(min_length=1, max_length=39)
    role: str = Field(pattern="^(maintainer|reader)$")


class MemberOut(BaseModel):
    handle: str
    role: str
    display_name: str | None
    avatar_url: str | None


class BrainIn(BaseModel):
    slug: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    visibility: str = Field(default="private", pattern="^(public|private)$")


# An OCI tag (distribution spec) and a repository reference without tag or digest: what the web writes into a pull
# command, so nothing else may be stored there. The repository is checked once link_brain has normalised it.
TAG_PATTERN = r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,127}$"
REPOSITORY_RE = re.compile(r"[a-z0-9][a-z0-9.-]*(?::[0-9]+)?(?:/[a-z0-9][a-z0-9._-]*)+")  # use fullmatch


def _tag_or_latest(value: object) -> object:
    """A default tag as given, trimmed; blank means latest, as it always has. The pattern is checked after this."""
    if isinstance(value, str):
        return value.strip() or "latest"
    return value


class LinkIn(BaseModel):
    repository: str = Field(min_length=5, max_length=300)
    slug: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    visibility: str = Field(default="private", pattern="^(public|private)$")
    default_tag: str | None = Field(default=None, max_length=128, pattern=TAG_PATTERN)
    credential_id: uuid.UUID | None = None

    _default_tag = field_validator("default_tag", mode="before")(_tag_or_latest)


class BrainPatch(BaseModel):
    description: str | None = Field(default=None, max_length=2000)
    visibility: str | None = Field(default=None, pattern="^(public|private)$")
    default_tag: str | None = Field(default=None, max_length=128, pattern=TAG_PATTERN)
    # who the owner lets read scanned pages; empty for nobody
    ocr_recipient: str | None = Field(default=None, max_length=300)

    _default_tag = field_validator("default_tag", mode="before")(_tag_or_latest)


class HeadOut(BaseModel):
    tag: str
    branch: str | None
    manifest_digest: str
    snapshot_digest: str
    protocol_version: int | None
    trust_root_digest: str | None
    module_summary: dict[str, Any]
    history_count: int | None
    authenticity: str
    signers: list[dict[str, Any]]
    resolved_at: datetime


class BrainSummary(BaseModel):
    id: uuid.UUID
    slug: str
    description: str | None
    visibility: str
    provider: str
    repository: str
    default_tag: str
    credential_id: uuid.UUID | None = None
    created_at: datetime
    head: HeadOut | None
    # linked brains only: write capability and the last registry poll or webhook re-read
    external_can_push: bool = False
    last_synced_at: datetime | None = None
    sync_error_code: str | None = None


class LinkOut(BrainSummary):
    index_errors: dict[str, str] = Field(default_factory=dict)


class ProjectOut(BaseModel):
    id: uuid.UUID
    owner: str
    slug: str
    name: str
    description: str | None
    created_at: datetime
    role: str | None  # the caller's role, None for a visitor
    brains: list[BrainSummary]
