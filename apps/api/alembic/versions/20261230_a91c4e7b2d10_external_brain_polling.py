"""Polling backoff and a durable sync trigger for linked external brains.

Revision ID: a91c4e7b2d10
Revises: 6d389cc492dc
Create Date: 2026-12-30 11:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a91c4e7b2d10"
down_revision = "6d389cc492dc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("brains", sa.Column("sync_etag", sa.String(length=128), nullable=True))
    op.add_column("brains", sa.Column("next_poll_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("brains", sa.Column("poll_failures", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("brains", sa.Column("sync_pending", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_brains_next_poll_at", "brains", ["next_poll_at"])


def downgrade() -> None:
    op.drop_index("ix_brains_next_poll_at", table_name="brains")
    op.drop_column("brains", "sync_pending")
    op.drop_column("brains", "poll_failures")
    op.drop_column("brains", "next_poll_at")
    op.drop_column("brains", "sync_etag")
