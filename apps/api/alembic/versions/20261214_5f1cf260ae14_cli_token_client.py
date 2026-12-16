"""Identify CLI access tokens."""

import sqlalchemy as sa
from alembic import op

revision = "5f1cf260ae14"
down_revision = "1ce391a8abc2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("personal_access_tokens", sa.Column("client", sa.String(32), nullable=True))


def downgrade() -> None:
    op.drop_column("personal_access_tokens", "client")
