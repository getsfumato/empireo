"""usage events are read by account and period

Revision ID: b41d7e02c9aa
Revises: 3e7c1a9f5b20
Create Date: 2026-12-26 12:30:00
"""

from __future__ import annotations

from alembic import op

revision = "b41d7e02c9aa"
down_revision = "3e7c1a9f5b20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_usage_events_user_id_occurred_at", "usage_events", ["user_id", "occurred_at"])
    op.drop_index("ix_usage_events_user_id", table_name="usage_events")


def downgrade() -> None:
    op.create_index("ix_usage_events_user_id", "usage_events", ["user_id"])
    op.drop_index("ix_usage_events_user_id_occurred_at", table_name="usage_events")
