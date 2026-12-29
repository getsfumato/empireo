"""Bind delegated runtime jobs to an OAuth client."""

import sqlalchemy as sa
from alembic import op

revision = "2cca85ea421e"
down_revision = "1bf4a1ea5c09"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runtime_jobs", sa.Column("mcp_request", sa.String(64)))
    op.create_unique_constraint("uq_runtime_jobs_mcp_request", "runtime_jobs", ["mcp_request"])
    op.add_column("runtime_jobs", sa.Column("mcp_source", sa.Uuid()))
    op.add_column("runtime_jobs", sa.Column("mcp_actor", sa.String(64)))


def downgrade() -> None:
    op.drop_column("runtime_jobs", "mcp_source")
    op.drop_constraint("uq_runtime_jobs_mcp_request", "runtime_jobs", type_="unique")
    op.drop_column("runtime_jobs", "mcp_request")
    op.drop_column("runtime_jobs", "mcp_actor")
