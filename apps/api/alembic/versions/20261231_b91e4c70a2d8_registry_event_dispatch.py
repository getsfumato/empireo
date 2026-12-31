"""Track index dispatch, retries and backoff on registry push events.

Revision ID: b91e4c70a2d8
Revises: a7c3e91b4d20
Create Date: 2026-12-31 18:40:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b91e4c70a2d8"
down_revision = "a7c3e91b4d20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("registry_events", sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("registry_events", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("registry_events", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True))
    op.alter_column("registry_events", "attempts", server_default=None)


def downgrade() -> None:
    op.drop_column("registry_events", "next_attempt_at")
    op.drop_column("registry_events", "attempts")
    op.drop_column("registry_events", "queued_at")
