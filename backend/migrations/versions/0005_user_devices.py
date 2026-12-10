"""Register browsers that may participate in playback synchronization.

Revision ID: 0005_user_devices
Revises: 0004_playback_state
"""
from alembic import op
import sqlalchemy as sa


revision = "0005_user_devices"
down_revision = "0004_playback_state"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("user_devices"):
        return

    op.create_table(
        "user_devices",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=False),
        sa.Column("device_name", sa.String(length=100), nullable=False),
        sa.Column("platform", sa.String(length=32), nullable=False, server_default="web"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "device_id", name="uq_user_devices_identity"),
    )
    op.create_index(
        "ix_user_devices_user_seen",
        "user_devices",
        ["user_id", "last_seen_at"],
        unique=False,
    )


def downgrade() -> None:
    # Preserve device history by default; drop only after an explicit backup.
    pass
