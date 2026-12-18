from sqlalchemy.ext.asyncio import AsyncSession

from app.models.security_event import SecurityEvent


SECURITY_EVENT_TYPES = frozenset({
    "login_success",
    "logout",
    "remote_sign_out",
    "other_sessions_revoked",
    "password_changed",
    "password_reset",
    "device_registered",
    "device_renamed",
    "device_forgotten",
    "playback_handoff",
})
SECURITY_EVENT_SEVERITIES = frozenset({"info", "warning", "critical"})
SAFE_DETAIL_KEYS = frozenset({
    "revoked_count",
    "playback_state_cleared",
})


def sanitize_security_details(details: dict | None) -> dict | None:
    """Keep only small, non-secret counters/flags in the audit metadata."""
    if not details:
        return None

    safe: dict = {}
    for key in SAFE_DETAIL_KEYS:
        value = details.get(key)
        if isinstance(value, bool):
            safe[key] = value
        elif isinstance(value, int) and value >= 0:
            safe[key] = value
    return safe or None


def record_security_event(
    db: AsyncSession,
    *,
    user_id: int,
    event_type: str,
    description: str,
    severity: str = "info",
    device_id: str | None = None,
    device_name: str | None = None,
    details: dict | None = None,
) -> SecurityEvent:
    """Add an event to the caller's transaction; never stores tokens or passwords."""
    if event_type not in SECURITY_EVENT_TYPES:
        raise ValueError("Unsupported security event type")
    if severity not in SECURITY_EVENT_SEVERITIES:
        raise ValueError("Unsupported security event severity")

    event = SecurityEvent(
        user_id=user_id,
        event_type=event_type,
        severity=severity,
        description=" ".join(description.split())[:180],
        device_id=(device_id or "")[:64] or None,
        device_name=" ".join((device_name or "").split())[:100] or None,
        details=sanitize_security_details(details),
    )
    db.add(event)
    return event
