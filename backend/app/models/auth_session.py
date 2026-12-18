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


class UserAuthSession(Base):
    """A revocable login session bound to one CloudTune browser identity."""

    __tablename__ = "auth_sessions"
    __table_args__ = (
        UniqueConstraint("session_id", name="uq_auth_sessions_session_id"),
        Index("ix_auth_sessions_user_active", "user_id", "revoked_at", "expires_at"),
    )

    id = Column(Integer, primary_key=True)
    session_id = Column(String(36), nullable=False)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    device_id = Column(String(64), nullable=True)
    device_name = Column(String(100), nullable=False, default="Unknown browser")
    user_agent = Column(String(255), nullable=False, default="")
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    last_seen_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
