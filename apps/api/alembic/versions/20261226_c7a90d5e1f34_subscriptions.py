"""subscriptions and the billing events already applied

Revision ID: c7a90d5e1f34
Revises: b41d7e02c9aa
Create Date: 2026-12-26 16:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "c7a90d5e1f34"
down_revision = "b41d7e02c9aa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("closed_accounts", sa.Column("polar_customer", sa.Uuid(), nullable=True))
    op.create_table(
        "subscriptions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("polar_id", sa.String(64), nullable=False),
        sa.Column("plan", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_subscriptions_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", name="pk_subscriptions"),
        sa.UniqueConstraint("polar_id", name="uq_subscriptions_polar_id"),
    )
    op.create_table(
        "billing_events",
        sa.Column("id", sa.String(128), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_billing_events"),
    )


def downgrade() -> None:
    op.drop_table("billing_events")
    op.drop_table("subscriptions")
    op.drop_column("closed_accounts", "polar_customer")
