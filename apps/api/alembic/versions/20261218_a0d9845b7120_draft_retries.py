"""Reserve a draft before dispatch. Legacy jobs keep a null submission key."""

import sqlalchemy as sa
from alembic import op

revision = "a0d9845b7120"
down_revision = "bd86997241bc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runtime_jobs", sa.Column("submission_key", sa.String(64), nullable=True))
    op.add_column("runtime_jobs", sa.Column("request_hash", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_runtime_jobs_submission_key", "runtime_jobs", ["submission_key"])
    op.alter_column("runtime_jobs", "upstream_id", nullable=True)


def downgrade() -> None:
    # Refuse to discard unresolved submissions during a downgrade.
    op.alter_column("runtime_jobs", "upstream_id", nullable=False)
    op.drop_constraint("uq_runtime_jobs_submission_key", "runtime_jobs", type_="unique")
    op.drop_column("runtime_jobs", "request_hash")
    op.drop_column("runtime_jobs", "submission_key")
