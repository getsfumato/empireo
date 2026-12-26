from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ProposalIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str | None = Field(default=None, max_length=4000)
    source_repository: str = Field(min_length=5, max_length=300)
    source_tag: str = Field(default="latest", pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}$")
    target_branch: str = Field(default="main", min_length=1, max_length=128)


class ProposalOut(BaseModel):
    id: uuid.UUID
    number: int
    title: str
    body: str | None
    state: str
    target_branch: str
    source_repository: str
    source_tag: str
    source_snapshot_digest: str | None
    target_head_digest_at_plan: str | None
    ancestor_digest: str | None
    plan_summary: dict[str, Any] | None
    authenticity: dict[str, Any] | None
    error: dict[str, Any] | None
    opened_by: str | None
    created_at: datetime
    planned_at: datetime | None
    closed_at: datetime | None
    merged_snapshot_digest: str | None


class ProposalState(BaseModel):
    state: str


class ProposalDetail(ProposalOut):
    plan: dict[str, Any] | None
    merge_commands: str
    # whether the caller may re-plan or close it now: the opener or a writer, on a proposal not yet merged or closed
    can_act: bool = False
