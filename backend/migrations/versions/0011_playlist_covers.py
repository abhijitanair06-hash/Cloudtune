"""Add optional library-song artwork to playlists.

Revision ID: 0011_playlist_covers
Revises: 0010_password_reset_tokens
"""

from alembic import op
import sqlalchemy as sa


revision = "0011_playlist_covers"
down_revision = "0010_password_reset_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user_playlists",
        sa.Column("cover_song_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_user_playlists_cover_song_id_songs",
        "user_playlists",
        "songs",
        ["cover_song_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_user_playlists_cover_song_id",
        "user_playlists",
        ["cover_song_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_user_playlists_cover_song_id", table_name="user_playlists")
    op.drop_constraint(
        "fk_user_playlists_cover_song_id_songs",
        "user_playlists",
        type_="foreignkey",
    )
    op.drop_column("user_playlists", "cover_song_id")
