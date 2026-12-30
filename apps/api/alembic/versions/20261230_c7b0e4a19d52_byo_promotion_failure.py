"""Record why a BYO publication stopped, without changing hosted signing requests."""

import sqlalchemy as sa
from alembic import op

revision = "c7b0e4a19d52"
down_revision = "8e1d4a90b7c6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("signing_requests", sa.Column("failure_code", sa.String(64)))


def downgrade() -> None:
    op.drop_column("signing_requests", "failure_code")
