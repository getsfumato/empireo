"""a key speaks for an account once it signed; a repository name is given out once

Revision ID: d18f4b6a7c02
Revises: c7a90d5e1f34
Create Date: 2026-12-27 10:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "d18f4b6a7c02"
down_revision = "c7a90d5e1f34"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_ssh_keys_fingerprint", "ssh_keys", type_="unique")
    op.create_unique_constraint("uq_ssh_keys_user_id_fingerprint", "ssh_keys", ["user_id", "fingerprint"])
    op.create_index(
        "uq_ssh_keys_verified_fingerprint",
        "ssh_keys",
        ["fingerprint"],
        unique=True,
        postgresql_where=sa.text("verified_at is not null"),
    )
    # nobody had proved a key, so no signature may go on naming whoever listed it
    op.execute("UPDATE signatures SET user_id = NULL")
    op.execute("UPDATE trust_root_keys SET user_id = NULL")
    op.execute(
        "UPDATE brain_heads SET signers = coalesce("
        "(SELECT jsonb_agg(s - 'user_id' ORDER BY n) FROM jsonb_array_elements(signers) WITH ORDINALITY AS t(s, n)),"
        " '[]'::jsonb) WHERE jsonb_typeof(signers) = 'array'"
    )
    op.create_table(
        "repository_names",
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("name", name="pk_repository_names"),
    )
    op.execute(
        "INSERT INTO repository_names (name, created_at) "
        "SELECT repository, created_at FROM brains WHERE provider = 'hosted'"
    )


def downgrade() -> None:
    op.drop_table("repository_names")
    # one row per fingerprint, as before: the proved one, else the oldest
    op.execute(
        "DELETE FROM ssh_keys k USING ssh_keys o WHERE k.fingerprint = o.fingerprint AND k.id <> o.id "
        "AND (o.verified_at IS NULL, o.created_at, o.id) < (k.verified_at IS NULL, k.created_at, k.id)"
    )
    op.drop_index("uq_ssh_keys_verified_fingerprint", table_name="ssh_keys")
    op.drop_constraint("uq_ssh_keys_user_id_fingerprint", "ssh_keys", type_="unique")
    op.create_unique_constraint("uq_ssh_keys_fingerprint", "ssh_keys", ["fingerprint"])
