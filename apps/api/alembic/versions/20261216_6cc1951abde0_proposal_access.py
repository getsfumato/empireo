"""Bind proposal work to the initiating account and the original source identity."""

import sqlalchemy as sa
from alembic import op

revision = "6cc1951abde0"
down_revision = "d871a0c33b65"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("proposals", sa.Column("planning_user_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_planning_user", "proposals", "users", ["planning_user_id"], ["id"], ondelete="SET NULL")
    # Retain a tombstone when a linked source disappears. A reused name must never unlock its old plan.
    op.add_column("proposals", sa.Column("source_brain_id", sa.Uuid(), nullable=True))
    op.execute("UPDATE proposals SET planning_user_id = opened_by")
    op.execute(
        "UPDATE proposals SET source_brain_id = brains.id FROM brains "
        "WHERE brains.repository = proposals.source_repository"
    )


def downgrade() -> None:
    op.drop_column("proposals", "source_brain_id")
    op.drop_constraint("fk_planning_user", "proposals", type_="foreignkey")
    op.drop_column("proposals", "planning_user_id")
