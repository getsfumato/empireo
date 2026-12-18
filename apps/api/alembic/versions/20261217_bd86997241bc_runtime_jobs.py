"""Record ownership of private draft jobs without storing credentials or source URIs."""

import sqlalchemy as sa
from alembic import op

revision = "bd86997241bc"
down_revision = "d871a0c33b65"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "runtime_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("brain_id", sa.Uuid(), sa.ForeignKey("brains.id", ondelete="CASCADE"), nullable=False),
        sa.Column("upstream_id", sa.Uuid(), unique=True, nullable=False),
        sa.Column("tag", sa.String(128), nullable=False),
        sa.Column("manifest_digest", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("runtime_jobs")
