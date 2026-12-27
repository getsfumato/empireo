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
    # a signature names only whoever proved its key: nobody, unless this runs again after a downgrade
    owner = "(SELECT k.user_id FROM ssh_keys k WHERE k.verified_at IS NOT NULL AND k.fingerprint = {})"
    op.execute(
        "UPDATE signatures s SET user_id = CASE WHEN s.outcome = 'valid' THEN "
        + owner.format("s.key_fingerprint")
        + " END"
    )
    op.execute("UPDATE trust_root_keys t SET user_id = " + owner.format("t.fingerprint"))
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
    # and those pushed to whose brain is gone: their tags are still in the registry
    op.execute(
        "INSERT INTO repository_names (name, created_at) SELECT repository, min(received_at) FROM registry_events "
        "WHERE action = 'push' GROUP BY repository ON CONFLICT DO NOTHING"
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
