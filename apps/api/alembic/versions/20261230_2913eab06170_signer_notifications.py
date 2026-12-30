"""One optional signer notification subscription per CLI login."""

import sqlalchemy as sa
from alembic import op

revision = "2913eab06170"
down_revision = "edc692c8a9b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("personal_access_tokens", sa.Column("pair_hash", sa.String(64)))
    op.add_column("personal_access_tokens", sa.Column("pair_until", sa.DateTime(timezone=True)))
    op.add_column("personal_access_tokens", sa.Column("paired_id", sa.Uuid()))


def downgrade() -> None:
    for name in ("paired_id", "pair_until", "pair_hash"):
        op.drop_column("personal_access_tokens", name)
