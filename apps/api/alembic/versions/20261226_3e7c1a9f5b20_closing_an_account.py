"""closing an account: usage outlives its owner, a handle is never reissued

Revision ID: 3e7c1a9f5b20
Revises: d6098da38d75
Create Date: 2026-12-26 11:40:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "3e7c1a9f5b20"
down_revision = "d6098da38d75"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "closed_accounts",
        sa.Column("clerk_user_id", sa.String(64), primary_key=True),
        sa.Column("handle", sa.String(39), nullable=True, unique=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column("users", sa.Column("closing_at", sa.DateTime(timezone=True), nullable=True))
    op.alter_column("usage_events", "user_id", existing_type=sa.Uuid(), nullable=True)
    op.drop_constraint("fk_usage_events_user_id_users", "usage_events", type_="foreignkey")
    op.create_foreign_key(
        "fk_usage_events_user_id_users", "usage_events", "users", ["user_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    op.drop_constraint("fk_usage_events_user_id_users", "usage_events", type_="foreignkey")
    op.create_foreign_key("fk_usage_events_user_id_users", "usage_events", "users", ["user_id"], ["id"])
    # the column required an owner before; the usage of closed accounts has none
    op.execute("DELETE FROM usage_events WHERE user_id IS NULL")
    op.alter_column("usage_events", "user_id", existing_type=sa.Uuid(), nullable=False)
    op.drop_column("users", "closing_at")
    op.drop_table("closed_accounts")
