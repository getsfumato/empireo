"""Where the drafts of a brain are published. Null until the first one."""

import sqlalchemy as sa
from alembic import op

revision = "b7e4a1c93d58"
down_revision = "a4c1e97d2b55"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("brains", sa.Column("draft_repository", sa.String(300), nullable=True))
    op.create_unique_constraint("uq_brains_draft_repository", "brains", ["draft_repository"])


def downgrade() -> None:
    op.drop_constraint("uq_brains_draft_repository", "brains", type_="unique")
    op.drop_column("brains", "draft_repository")
