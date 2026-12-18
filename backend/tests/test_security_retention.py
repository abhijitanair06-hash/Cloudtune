from datetime import datetime, timedelta, timezone

import pytest

from app.core.security_retention import (
    DEFAULT_SECURITY_EVENT_RETENTION_DAYS,
    MAX_SECURITY_EVENT_RETENTION_DAYS,
    MIN_SECURITY_EVENT_RETENTION_DAYS,
    security_event_retention_cutoff,
)


def test_default_security_event_retention_is_one_year():
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)

    cutoff = security_event_retention_cutoff(now=now)

    assert cutoff == now - timedelta(days=DEFAULT_SECURITY_EVENT_RETENTION_DAYS)


def test_security_event_retention_normalizes_naive_and_non_utc_datetimes():
    naive = datetime(2026, 12, 10, 12, 0)
    cutoff = security_event_retention_cutoff(30, now=naive)

    assert cutoff.tzinfo == timezone.utc
    assert cutoff == naive.replace(tzinfo=timezone.utc) - timedelta(days=30)


@pytest.mark.parametrize(
    "days",
    [
        MIN_SECURITY_EVENT_RETENTION_DAYS - 1,
        MAX_SECURITY_EVENT_RETENTION_DAYS + 1,
        True,
        30.5,
        "180",
    ],
)
def test_security_event_retention_rejects_unsafe_or_non_integer_windows(days):
    with pytest.raises(ValueError):
        security_event_retention_cutoff(days)


def test_retention_cutoff_is_deterministic_for_supplied_now():
    now = datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=5, minutes=30)))

    cutoff = security_event_retention_cutoff(180, now=now)

    assert cutoff == now.astimezone(timezone.utc) - timedelta(days=180)
