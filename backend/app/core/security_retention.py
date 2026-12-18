from datetime import datetime, timedelta, timezone


DEFAULT_SECURITY_EVENT_RETENTION_DAYS = 365
MIN_SECURITY_EVENT_RETENTION_DAYS = 30
MAX_SECURITY_EVENT_RETENTION_DAYS = 3650


def security_event_retention_cutoff(
    retention_days: int = DEFAULT_SECURITY_EVENT_RETENTION_DAYS,
    *,
    now: datetime | None = None,
) -> datetime:
    """Return a UTC-aware cutoff after validating a conservative retention window."""
    if isinstance(retention_days, bool) or not isinstance(retention_days, int):
        raise ValueError("Retention days must be an integer")
    if not MIN_SECURITY_EVENT_RETENTION_DAYS <= retention_days <= MAX_SECURITY_EVENT_RETENTION_DAYS:
        raise ValueError(
            f"Retention days must be between {MIN_SECURITY_EVENT_RETENTION_DAYS} "
            f"and {MAX_SECURITY_EVENT_RETENTION_DAYS}"
        )

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    else:
        current = current.astimezone(timezone.utc)
    return current - timedelta(days=retention_days)
