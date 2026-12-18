"""join proposal access and draft retries

Revision ID: d6098da38d75
Revises: 6cc1951abde0, a0d9845b7120
Create Date: 2026-12-18 17:22:58.027638
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "d6098da38d75"
down_revision = ("6cc1951abde0", "a0d9845b7120")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
