"""Give each proposal plan a distinct attempt so a retry cannot keep a stale result."""

import sqlalchemy as sa
from alembic import op

revision = "1eddd5d969b8"
down_revision = "d4a1c8e27b90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("proposals", sa.Column("plan_attempt", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("proposals", "plan_attempt")
