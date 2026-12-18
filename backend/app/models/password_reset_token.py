from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func

from app.db.database import Base


class PasswordResetToken(Base):
    """Hashed, expiring, single-use email recovery token."""

    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
        Index(
            "ix_password_reset_tokens_user_active",
            "user_id",
            "used_at",
            "expires_at",
        ),
        Index(
            "ix_password_reset_tokens_user_created",
            "user_id",
            "created_at",
        ),
        Index("ix_password_reset_tokens_expires_at", "expires_at"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash = Column(String(64), nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
