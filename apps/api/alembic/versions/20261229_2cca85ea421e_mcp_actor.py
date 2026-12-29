"""Bind delegated runtime jobs to an OAuth client."""

import sqlalchemy as sa
from alembic import op

revision = "2cca85ea421e"
down_revision = "1bf4a1ea5c09"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runtime_jobs", sa.Column("mcp_actor", sa.String(64)))


def downgrade() -> None:
    op.drop_column("runtime_jobs", "mcp_actor")
