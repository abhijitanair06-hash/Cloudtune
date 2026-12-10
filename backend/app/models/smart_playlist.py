from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, func

from app.db.database import Base


class SmartPlaylist(Base):
    """A saved rule set whose track list is evaluated from the user's own library."""

    __tablename__ = "smart_playlists"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(80), nullable=False)
    rules = Column(JSON, nullable=False, default=dict)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
