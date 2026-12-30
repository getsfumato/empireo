"""BYO registry provider fields, capability flags and webhook secret.

Revision ID: c8f1a2b94e70
Revises: 2cca85ea421e
Create Date: 2026-12-29 14:30:00

Independent of signing, runtime jobs and MCP draft tables. Re-pointed onto the Hito 3 head after #172 and #183.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "c8f1a2b94e70"
down_revision = "2cca85ea421e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "registry_credentials",
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="oci"),
    )
    op.add_column(
        "registry_credentials",
        sa.Column("config", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.add_column(
        "registry_credentials",
        sa.Column("status", sa.String(length=16), nullable=False, server_default="unverified"),
    )
    op.add_column(
        "registry_credentials",
        sa.Column("can_pull", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "registry_credentials",
        sa.Column("can_push", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("registry_credentials", sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("registry_credentials", sa.Column("last_error_code", sa.String(length=64), nullable=True))
    op.add_column("brains", sa.Column("external_can_push", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("brains", sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("brains", sa.Column("sync_error_code", sa.String(length=64), nullable=True))
    op.add_column("brains", sa.Column("webhook_secret_ciphertext", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column("brains", "webhook_secret_ciphertext")
    op.drop_column("brains", "sync_error_code")
    op.drop_column("brains", "last_synced_at")
    op.drop_column("brains", "external_can_push")
    op.drop_column("registry_credentials", "last_error_code")
    op.drop_column("registry_credentials", "last_checked_at")
    op.drop_column("registry_credentials", "can_push")
    op.drop_column("registry_credentials", "can_pull")
    op.drop_column("registry_credentials", "status")
    op.drop_column("registry_credentials", "config")
    op.drop_column("registry_credentials", "provider")
