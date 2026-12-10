from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    func,
)

from app.db.database import Base


class SecurityEvent(Base):
    """A minimal account-scoped record of security-relevant actions."""

    __tablename__ = "security_events"
    __table_args__ = (
        Index("ix_security_events_user_created", "user_id", "created_at"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    event_type = Column(String(48), nullable=False)
    severity = Column(String(12), nullable=False, default="info", server_default="info")
    description = Column(String(180), nullable=False)
    device_id = Column(String(64), nullable=True)
    device_name = Column(String(100), nullable=True)
    details = Column(JSON, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
