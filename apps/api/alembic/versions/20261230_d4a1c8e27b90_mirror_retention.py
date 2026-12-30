"""Record a BYO review mirror for cleanup before the mirror is written."""

import sqlalchemy as sa
from alembic import op

revision = "d4a1c8e27b90"
down_revision = "c7b0e4a19d52"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mirror_retention",
        sa.Column("brain_id", sa.Uuid(), sa.ForeignKey("brains.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("repository", sa.String(300), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_attempt", sa.DateTime(timezone=True), index=True),
    )


def downgrade() -> None:
    op.drop_table("mirror_retention")
