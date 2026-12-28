"""what each hosted brain occupies in the registry

Revision ID: e52a9c1b7f60
Revises: d18f4b6a7c02
Create Date: 2026-12-28 10:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "e52a9c1b7f60"
down_revision = "d18f4b6a7c02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "brain_footprints",
        sa.Column("brain_id", sa.Uuid(), nullable=False),
        sa.Column("blobs", JSONB(), nullable=False),
        sa.Column("branches", sa.Integer(), nullable=False),
        sa.Column("measured_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["brain_id"], ["brains.id"], name="fk_brain_footprints_brain_id_brains", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("brain_id", name="pk_brain_footprints"),
    )


def downgrade() -> None:
    op.drop_table("brain_footprints")
