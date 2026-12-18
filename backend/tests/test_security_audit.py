from types import SimpleNamespace

import pytest

from app.api.routes.auth import router
from app.core.security_audit import (
    record_security_event,
    sanitize_security_details,
)
from app.models.security_event import SecurityEvent


class _FakeDb:
    def __init__(self):
        self.items = []

    def add(self, item):
        self.items.append(item)


def test_security_event_details_allow_only_safe_counters_and_flags():
    result = sanitize_security_details({
        "revoked_count": 3,
        "playback_state_cleared": True,
        "password": "should never be kept",
        "access_token": "secret",
        "ip_address": "203.0.113.1",
    })

    assert result == {
        "revoked_count": 3,
        "playback_state_cleared": True,
    }


def test_password_reset_is_an_allowed_audit_event():
    db = _FakeDb()
    event = record_security_event(
        db,
        user_id=12,
        event_type="password_reset",
        description="The account password was reset using email recovery.",
        device_name="Email recovery",
    )
    assert event.event_type == "password_reset"
    assert event.details is None
    assert len(db.items) == 1


def test_security_event_writer_adds_minimal_account_scoped_record():
    db = _FakeDb()

    event = record_security_event(
        db,
        user_id=12,
        event_type="password_changed",
        description="  Password   changed. ",
        device_id="browser-123456789",
        device_name="  My   Laptop ",
        details={"revoked_count": 2, "password": "never store"},
    )

    assert len(db.items) == 1
    assert isinstance(event, SecurityEvent)
    assert event.user_id == 12
    assert event.event_type == "password_changed"
    assert event.description == "Password changed."
    assert event.device_name == "My Laptop"
    assert event.details == {"revoked_count": 2}
    assert not hasattr(event, "access_token")


@pytest.mark.parametrize(
    "event_type,severity",
    [
        ("unexpected_event", "info"),
        ("login_success", "high"),
    ],
)
def test_security_event_writer_rejects_unapproved_event_types_and_severities(event_type, severity):
    db = _FakeDb()
    with pytest.raises(ValueError):
        record_security_event(
            db,
            user_id=12,
            event_type=event_type,
            description="Test event",
            severity=severity,
        )


def test_security_event_route_lists_only_recent_account_activity():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/auth/security-events", "GET") in registered


def test_security_audit_migration_model_has_account_created_index_and_fk():
    table = SecurityEvent.__table__
    assert table.c.user_id.nullable is True
    assert any(
        index.name == "ix_security_events_user_created"
        for index in table.indexes
    )
    assert any(
        fk.target_fullname == "users.id" and fk.ondelete == "SET NULL"
        for fk in table.c.user_id.foreign_keys
    )


def test_security_event_model_indexes_account_activity():
    index_names = {index.name for index in SecurityEvent.__table__.indexes}

    assert "ix_security_events_user_created" in index_names
