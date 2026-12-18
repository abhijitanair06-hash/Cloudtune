from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)

from app.db.database import Base


class RecommendationFeedback(Base):
    """The signed-in user's explicit preference for one recommendation."""

    __tablename__ = "recommendation_feedback"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "song_id",
            name="uq_recommendation_feedback_user_song",
        ),
        Index(
            "ix_recommendation_feedback_user_sentiment",
            "user_id",
            "sentiment",
        ),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    song_id = Column(
        Integer,
        ForeignKey("songs.id", ondelete="CASCADE"),
        nullable=False,
    )
    sentiment = Column(String(8), nullable=False)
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
