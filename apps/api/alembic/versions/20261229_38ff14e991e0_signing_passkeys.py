"""One-use signing challenges and independent passkey confirmations."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "38ff14e991e0"
down_revision = "2cca85ea421e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "signing_credentials",
        sa.Column("credential", sa.Text(), primary_key=True),
        sa.Column("key_id", sa.Uuid(), sa.ForeignKey("ssh_keys.id", ondelete="CASCADE"), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("salt", sa.Text(), nullable=False),
        sa.Column("user_handle", sa.Uuid(), nullable=False, unique=True),
        sa.Column("material", sa.LargeBinary(), nullable=False),
        sa.Column("counter", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "passkey_tickets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("intent", JSONB(), nullable=False),
        sa.Column("challenge", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("credential", sa.Text()),
        sa.Column("registration", sa.LargeBinary()),
        sa.Column("counter", sa.BigInteger()),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("consumed", sa.Text()),
    )
    op.create_table(
        "passkey_confirmations",
        sa.Column("ticket", sa.Uuid(), primary_key=True),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("record_digest", sa.String(71), nullable=False, index=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot", sa.String(71), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("credential", sa.Text(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("passkey_confirmations")
    op.drop_table("passkey_tickets")
    op.drop_table("signing_credentials")
