"""Remember who may read the scanned pages of a brain, and what a job was sent with."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "8e1d4a90b7c6"
down_revision = "5b0f7c3de981"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("brains", sa.Column("ocr_recipient", sa.String(300)))
    op.add_column("runtime_jobs", sa.Column("ocr", JSONB))


def downgrade() -> None:
    op.drop_column("runtime_jobs", "ocr")
    op.drop_column("brains", "ocr_recipient")
