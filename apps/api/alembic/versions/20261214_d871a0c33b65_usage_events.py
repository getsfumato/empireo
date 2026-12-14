"""Usage outbox and account entitlements."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "d871a0c33b65"
down_revision = "5f1cf260ae14"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "usage_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.Column("metadata", JSONB(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("external_id", sa.String(256), nullable=False, unique=True),
        sa.Column("dedupe", sa.String(128), nullable=True, unique=True),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "entitlements",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("plan", sa.String(32), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("capabilities", JSONB(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("entitlements")
    op.drop_table("usage_events")
