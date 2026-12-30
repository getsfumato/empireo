"""Remember when a linked brain was last asked to sync, so a later webhook is not cleared.

Revision ID: b4e8c1a07f29
Revises: a91c4e7b2d10
Create Date: 2026-12-30 12:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b4e8c1a07f29"
down_revision = "a91c4e7b2d10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("brains", sa.Column("sync_requested_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("brains", "sync_requested_at")
