"""Store per-user explicit feedback on personal recommendations.

Revision ID: 0008_recommendation_feedback
Revises: 0007_smart_playlists
"""
from alembic import op
import sqlalchemy as sa


revision = "0008_recommendation_feedback"
down_revision = "0007_smart_playlists"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("recommendation_feedback"):
        return

    op.create_table(
        "recommendation_feedback",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("song_id", sa.Integer(), nullable=False),
        sa.Column("sentiment", sa.String(length=8), nullable=False),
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
        sa.ForeignKeyConstraint(["song_id"], ["songs.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "user_id",
            "song_id",
            name="uq_recommendation_feedback_user_song",
        ),
    )
    op.create_index(
        "ix_recommendation_feedback_user_sentiment",
        "recommendation_feedback",
        ["user_id", "sentiment"],
        unique=False,
    )


def downgrade() -> None:
    # Keep preference history unless a backup and explicit cleanup are requested.
    pass
