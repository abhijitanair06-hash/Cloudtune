"""Record account-scoped security activity.

Revision ID: 0009_security_events
Revises: 0008_recommendation_feedback
"""
from alembic import op
import sqlalchemy as sa


revision = "0009_security_events"
down_revision = "0008_recommendation_feedback"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("security_events"):
        return

    op.create_table(
        "security_events",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("severity", sa.String(length=12), nullable=False, server_default="info"),
        sa.Column("description", sa.String(length=180), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=True),
        sa.Column("device_name", sa.String(length=100), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_security_events_user_created",
        "security_events",
        ["user_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    # Preserve security history by default. Drop only after a backup and explicit request.
    pass
