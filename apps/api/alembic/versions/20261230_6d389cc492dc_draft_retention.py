"""Schedule individual managed draft tags independently of the submitting account."""

import sqlalchemy as sa
from alembic import op

revision = "6d389cc492dc"
down_revision = "2913eab06170"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "draft_retention",
        sa.Column("job_id", sa.Uuid(), primary_key=True),
        sa.Column("brain_id", sa.Uuid(), sa.ForeignKey("brains.id", ondelete="CASCADE"), nullable=False),
        sa.Column("upstream_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("repository", sa.String(300), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_attempt", sa.DateTime(timezone=True), index=True),
    )


def downgrade() -> None:
    op.drop_table("draft_retention")
