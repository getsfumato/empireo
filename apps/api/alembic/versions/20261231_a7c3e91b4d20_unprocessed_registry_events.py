"""Index registry events the index job has not finished, so recovery can find them.

Revision ID: a7c3e91b4d20
Revises: d4a1c8e27b90
Create Date: 2026-12-31 18:20:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a7c3e91b4d20"
down_revision = "d4a1c8e27b90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_registry_events_unprocessed_repository",
        "registry_events",
        ["repository"],
        unique=False,
        postgresql_where=sa.text("processed_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_registry_events_unprocessed_repository", table_name="registry_events")
