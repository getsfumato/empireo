"""Private, expiring draft inputs."""

import sqlalchemy as sa
from alembic import op

revision = "f40d2ae61d08"
down_revision = "b7e4a1c93d58"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runtime_jobs", sa.Column("recover_until", sa.DateTime(timezone=True)))
    op.create_table(
        "draft_sources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("brain_id", sa.Uuid(), sa.ForeignKey("brains.id", ondelete="CASCADE"), nullable=False),
        sa.Column("media_type", sa.String(32), nullable=False),
        sa.Column("digest", sa.String(71), nullable=False),
        sa.Column("bucket", sa.String(63), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )


def downgrade() -> None:
    op.drop_column("runtime_jobs", "recover_until")
    op.drop_table("draft_sources")
