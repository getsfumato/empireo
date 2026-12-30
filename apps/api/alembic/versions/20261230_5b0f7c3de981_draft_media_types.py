"""Make room for the media type of a Word document."""

import sqlalchemy as sa
from alembic import op

revision = "5b0f7c3de981"
down_revision = "6d389cc492dc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("draft_sources", "media_type", existing_type=sa.String(32), type_=sa.String(128))


def downgrade() -> None:
    # What is staged is kept for a day; a type that no longer fits cannot be submitted by the older API either.
    op.execute("DELETE FROM draft_sources WHERE length(media_type) > 32")
    op.alter_column("draft_sources", "media_type", existing_type=sa.String(128), type_=sa.String(32))
