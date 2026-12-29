"""Private signing request inbox."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "e9d465efad50"
down_revision = "f40d2ae61d08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "signing_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(16), nullable=False, unique=True),
        sa.Column(
            "job_id", sa.Uuid(), sa.ForeignKey("runtime_jobs.id", ondelete="CASCADE"), unique=True, nullable=False
        ),
        sa.Column("repository", sa.String(300), nullable=False),
        sa.Column("draft_digest", sa.String(71), nullable=False),
        sa.Column("snapshot", sa.String(71), nullable=False),
        sa.Column("summary", JSONB(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("signing_requests")
