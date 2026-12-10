"""Save dynamic smart-playlist rules per user.

Revision ID: 0007_smart_playlists
Revises: 0006_auth_sessions
"""
from alembic import op
import sqlalchemy as sa


revision = "0007_smart_playlists"
down_revision = "0006_auth_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("smart_playlists"):
        return

    op.create_table(
        "smart_playlists",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_smart_playlists_user_id",
        "smart_playlists",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "uq_smart_playlists_user_name_ci",
        "smart_playlists",
        ["user_id", sa.text("lower(name)")],
        unique=True,
    )


def downgrade() -> None:
    # Preserve saved rule definitions by default; drop only after an explicit backup.
    pass
