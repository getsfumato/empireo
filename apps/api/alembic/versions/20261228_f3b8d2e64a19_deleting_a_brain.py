"""when a repository lost its brain and was emptied, and the registry's pause

Revision ID: f3b8d2e64a19
Revises: e52a9c1b7f60
Create Date: 2026-12-28 12:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "f3b8d2e64a19"
down_revision = "e52a9c1b7f60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # names whose brain went before this are left unmarked: deleting their files was not announced to anybody
    op.add_column("repository_names", sa.Column("gone_at", sa.DateTime(timezone=True)))
    op.add_column("repository_names", sa.Column("emptied_at", sa.DateTime(timezone=True)))
    op.create_table(
        "registry_pause",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("holder", sa.String(64), nullable=False),
        sa.Column("until", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_registry_pause"),
    )


def downgrade() -> None:
    op.drop_table("registry_pause")
    op.drop_column("repository_names", "emptied_at")
    op.drop_column("repository_names", "gone_at")
