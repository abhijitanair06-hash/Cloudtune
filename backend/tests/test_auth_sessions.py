import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from jose import jwt
from pydantic import ValidationError
from starlette.requests import Request

from app.api.routes.auth import _session_payload, router
from app.core.config import settings
from app.core.jwt import (
    ALGORITHM,
    ACCESS_TOKEN_COOKIE,
    create_access_token,
    get_current_user,
    session_is_active,
)
from app.models.auth_session import UserAuthSession
from app.schemas.user import PasswordChange, UserLogin


def test_login_schema_accepts_and_validates_browser_identity():
    payload = UserLogin(
        username="test-user",
        password="long-enough-secret",
        device_id="c8a3e8f7-6f98-4f6b-9a65-3c3b5d0d1a11",
        device_name="  My   Android  ",
    )

    assert payload.device_name == "My Android"
    assert payload.device_id.startswith("c8a3e8f7")


@pytest.mark.parametrize("device_id", ["short", "invalid/id", "x" * 65])
def test_login_schema_rejects_invalid_browser_identity(device_id):
    with pytest.raises(ValueError):
        UserLogin(username="test-user", password="pass", device_id=device_id)


def test_access_token_contains_revocable_session_id():
    session_id = "5e2c210b-ea43-4057-bd8a-47ab3b08d7c5"
    token = create_access_token({
        "sub": "7",
        "username": "ace",
        "sid": session_id,
    })
    payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[ALGORITHM])

    assert payload["sid"] == session_id
    assert payload["sub"] == "7"


def test_session_is_active_until_revoked_or_expired():
    now = datetime.now(timezone.utc)
    active = SimpleNamespace(revoked_at=None, expires_at=now + timedelta(days=1))
    expired = SimpleNamespace(revoked_at=None, expires_at=now - timedelta(seconds=1))
    revoked = SimpleNamespace(revoked_at=now, expires_at=now + timedelta(days=1))

    assert session_is_active(active, now) is True
    assert session_is_active(expired, now) is False
    assert session_is_active(revoked, now) is False
    assert session_is_active(None, now) is False


def test_session_payload_marks_only_the_current_login():
    now = datetime.now(timezone.utc)
    session = SimpleNamespace(
        session_id="current-session",
        device_id="browser-identity",
        device_name="Laptop",
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(days=30),
    )

    current = _session_payload(session, "current-session")
    remote = _session_payload(session, "other-session")

    assert current["is_current"] is True
    assert remote["is_current"] is False
    assert current["device_name"] == "Laptop"


class _FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class _FakeDb:
    def __init__(self, session):
        self.session = session
        self.commits = 0

    async def execute(self, _statement):
        return _FakeResult(self.session)

    async def commit(self):
        self.commits += 1


def _request_with_cookie(token: str) -> Request:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https",
        "path": "/api/library/favorites",
        "raw_path": b"/api/library/favorites",
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"cookie", f"{ACCESS_TOKEN_COOKIE}={token}".encode("ascii")),
        ],
        "server": ("cloudtune.test", 443),
        "client": ("127.0.0.1", 12345),
    }
    return Request(scope)


def test_auth_dependency_accepts_active_server_session():
    now = datetime.now(timezone.utc)
    session_id = "current-session"
    session = SimpleNamespace(
        session_id=session_id,
        user_id=7,
        revoked_at=None,
        expires_at=now + timedelta(days=1),
        last_seen_at=now,
    )
    db = _FakeDb(session)
    token = create_access_token({
        "sub": "7",
        "username": "ace",
        "sid": session_id,
    })

    result = asyncio.run(get_current_user(_request_with_cookie(token), None, db))

    assert result == {
        "user_id": 7,
        "username": "ace",
        "session_id": session_id,
    }


def test_auth_dependency_rejects_revoked_server_session():
    now = datetime.now(timezone.utc)
    session = SimpleNamespace(
        session_id="revoked-session",
        user_id=7,
        revoked_at=now,
        expires_at=now + timedelta(days=1),
        last_seen_at=now,
    )
    db = _FakeDb(session)
    token = create_access_token({
        "sub": "7",
        "username": "ace",
        "sid": "revoked-session",
    })

    with pytest.raises(HTTPException) as error:
        asyncio.run(get_current_user(_request_with_cookie(token), None, db))

    assert error.value.status_code == 401


def test_auth_dependency_rejects_legacy_stateless_tokens():
    token = create_access_token({"sub": "7", "username": "ace"})
    db = _FakeDb(None)

    with pytest.raises(HTTPException) as error:
        asyncio.run(get_current_user(_request_with_cookie(token), None, db))

    assert error.value.status_code == 401
    assert "sign in again" in error.value.detail.lower()



def test_password_change_requires_a_different_strong_password():
    payload = PasswordChange(
        current_password="old-password-123",
        new_password="new-password-456",
    )

    assert payload.new_password == "new-password-456"


@pytest.mark.parametrize(
    "values",
    [
        {"current_password": "", "new_password": "new-password-456"},
        {"current_password": "old-password-123", "new_password": "short"},
        {"current_password": "old-password-123", "new_password": "            "},
        {"current_password": "same-password-123", "new_password": "same-password-123"},
        {"current_password": "old-password-123", "new_password": "x" * 129},
    ],
)
def test_password_change_rejects_invalid_or_reused_passwords(values):
    with pytest.raises(ValidationError):
        PasswordChange(**values)


def test_auth_router_exposes_authenticated_password_change():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/auth/password", "PATCH") in registered


def test_auth_router_exposes_session_management_routes():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/auth/sessions", "GET") in registered
    assert ("/api/auth/sessions/{session_id}", "DELETE") in registered
    assert ("/api/auth/sessions/revoke-others", "POST") in registered
    assert ("/api/auth/logout", "POST") in registered



def test_auth_router_exposes_email_password_recovery_routes():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/auth/password-reset/request", "POST") in registered
    assert ("/api/auth/password-reset/confirm", "POST") in registered
