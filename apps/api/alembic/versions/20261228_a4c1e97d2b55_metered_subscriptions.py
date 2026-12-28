"""whether a subscription has the price of storage over the plan

Revision ID: a4c1e97d2b55
Revises: f3b8d2e64a19
Create Date: 2026-12-28 14:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a4c1e97d2b55"
down_revision = "f3b8d2e64a19"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("subscriptions", sa.Column("metered", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("subscriptions", "metered")
