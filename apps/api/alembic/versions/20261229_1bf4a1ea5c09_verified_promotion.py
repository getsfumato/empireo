"""One-use signing challenges and durable publication claims."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "1bf4a1ea5c09"
down_revision = "e9d465efad50"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "publication_fences",
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("repository", sa.String(300), primary_key=True),
        sa.Column("tag", sa.String(128), nullable=False),
        sa.Column("draft_digest", sa.String(71), nullable=False),
    )
    op.add_column(
        "signing_requests", sa.Column("confirmation", sa.String(16), nullable=False, server_default="passkey")
    )
    op.add_column("signing_requests", sa.Column("nonce_hash", sa.String(64)))
    op.add_column("signing_requests", sa.Column("challenge_expires", sa.DateTime(timezone=True)))
    op.add_column("signing_requests", sa.Column("fingerprint", sa.String(64)))
    op.add_column("signing_requests", sa.Column("signature", JSONB()))
    op.add_column("signing_requests", sa.Column("approved_at", sa.DateTime(timezone=True)))
    op.add_column("signing_requests", sa.Column("dispatched_at", sa.DateTime(timezone=True)))
    op.create_index(
        "uq_publishing_repo",
        "signing_requests",
        ["repository"],
        unique=True,
        postgresql_where=sa.text("status = 'publishing'"),
    )


def downgrade() -> None:
    op.drop_table("publication_fences")
    op.drop_index("uq_publishing_repo", table_name="signing_requests")
    for field in (
        "dispatched_at",
        "approved_at",
        "signature",
        "fingerprint",
        "challenge_expires",
        "nonce_hash",
        "confirmation",
    ):
        op.drop_column("signing_requests", field)
