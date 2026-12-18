import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks, HTTPException, Response
from starlette.requests import Request

from app.api.routes import auth
from app.schemas.user import PasswordResetConfirm, PasswordResetRequest


def make_request(path: str = "/api/auth/password-reset/request") -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": path,
            "headers": [],
            "query_string": b"",
            "scheme": "http",
            "server": ("localhost", 80),
            "client": ("127.0.0.1", 12345),
            "root_path": "",
        }
    )


class FakeResult:
    def __init__(self, value=None):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalar_one(self):
        return self.value


class FakeDb:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.added = []
        self.commits = 0
        self.executed = []

    async def execute(self, statement):
        self.executed.append(statement)
        if not self.results:
            return FakeResult()
        return self.results.pop(0)

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        self.commits += 1


def call_route(route, *args, **kwargs):
    original = getattr(route, "__wrapped__", route)
    return asyncio.run(original(*args, **kwargs))


def test_reset_token_is_stored_as_sha256_digest():
    raw = "high-entropy-single-use-token"
    digest = auth._hash_password_reset_token(raw)
    assert len(digest) == 64
    assert digest != raw
    assert digest == auth._hash_password_reset_token(raw)


def test_reset_token_expiration_and_single_use():
    now = datetime.now(timezone.utc)
    valid = SimpleNamespace(expires_at=now + timedelta(minutes=1), used_at=None)
    expired = SimpleNamespace(expires_at=now - timedelta(seconds=1), used_at=None)
    used = SimpleNamespace(expires_at=now + timedelta(minutes=1), used_at=now)
    assert auth._password_reset_token_is_valid(valid, now)
    assert not auth._password_reset_token_is_valid(expired, now)
    assert not auth._password_reset_token_is_valid(used, now)


def test_unknown_email_receives_generic_response(monkeypatch):
    monkeypatch.setattr(auth, "password_recovery_is_configured", lambda: True)
    db = FakeDb([FakeResult(None)])
    tasks = BackgroundTasks()
    result = call_route(
        auth.request_password_reset,
        make_request(),
        PasswordResetRequest(email="missing@example.test"),
        tasks,
        db,
    )
    assert result == auth._generic_password_reset_response()
    assert len(db.executed) == 1
    assert not tasks.tasks


def test_unconfigured_mailer_does_not_query_for_account(monkeypatch):
    monkeypatch.setattr(auth, "password_recovery_is_configured", lambda: False)

    class NoQueryDb(FakeDb):
        async def execute(self, statement):
            raise AssertionError("No account lookup should happen without SMTP")

    result = call_route(
        auth.request_password_reset,
        make_request(),
        PasswordResetRequest(email="missing@example.test"),
        BackgroundTasks(),
        NoQueryDb(),
    )
    assert result == auth._generic_password_reset_response()


def test_known_account_creates_only_a_hashed_token_and_queues_email(monkeypatch):
    monkeypatch.setattr(auth, "password_recovery_is_configured", lambda: True)
    monkeypatch.setattr(auth.secrets, "token_urlsafe", lambda _length: "x" * 64)
    user = SimpleNamespace(id=7, email="owner@example.test")
    db = FakeDb([FakeResult(user), FakeResult(None), FakeResult(0), FakeResult(None)])
    tasks = BackgroundTasks()

    result = call_route(
        auth.request_password_reset,
        make_request(),
        PasswordResetRequest(email="owner@example.test"),
        tasks,
        db,
    )

    assert result == auth._generic_password_reset_response()
    token_rows = [item for item in db.added if hasattr(item, "token_hash")]
    assert len(token_rows) == 1
    assert token_rows[0].token_hash == auth._hash_password_reset_token("x" * 64)
    assert token_rows[0].token_hash != "x" * 64
    assert token_rows[0].expires_at - token_rows[0].created_at == timedelta(minutes=30)
    assert db.commits == 1
    assert len(tasks.tasks) == 1
    assert tasks.tasks[0].args == ("owner@example.test", "x" * 64)


def test_account_request_limit_does_not_create_another_token(monkeypatch):
    monkeypatch.setattr(auth, "password_recovery_is_configured", lambda: True)
    user = SimpleNamespace(id=7, email="owner@example.test")
    db = FakeDb([FakeResult(user), FakeResult(None), FakeResult(3)])
    tasks = BackgroundTasks()

    result = call_route(
        auth.request_password_reset,
        make_request(),
        PasswordResetRequest(email="owner@example.test"),
        tasks,
        db,
    )

    assert result == auth._generic_password_reset_response()
    assert db.commits == 0
    assert not db.added
    assert not tasks.tasks


def test_password_reset_confirmation_changes_password_and_revokes_sessions(monkeypatch):
    now = datetime.now(timezone.utc)
    token_row = SimpleNamespace(
        id=1,
        user_id=7,
        token_hash=auth._hash_password_reset_token("z" * 64),
        expires_at=now + timedelta(minutes=10),
        used_at=None,
    )
    user = SimpleNamespace(id=7, password_hash="old-hash")
    db = FakeDb([FakeResult(token_row), FakeResult(user), FakeResult(None)])
    monkeypatch.setattr(auth, "verify_password", lambda _candidate, _stored: False)
    monkeypatch.setattr(auth, "hash_password", lambda value: "new-hash:" + value)

    response = Response()
    result = call_route(
        auth.confirm_password_reset,
        make_request("/api/auth/password-reset/confirm"),
        PasswordResetConfirm(token="z" * 64, new_password="a-new-long-password"),
        response,
        db,
    )

    assert result["status"] == "success"
    assert user.password_hash == "new-hash:a-new-long-password"
    assert token_row.used_at is not None
    assert db.commits == 1
    assert len(db.added) == 1
    assert db.added[0].event_type == "password_reset"
    assert "set-cookie" in response.headers


def test_used_or_expired_token_cannot_be_replayed():
    now = datetime.now(timezone.utc)
    token_row = SimpleNamespace(
        token_hash=auth._hash_password_reset_token("y" * 64),
        expires_at=now + timedelta(minutes=10),
        used_at=now,
    )
    db = FakeDb([FakeResult(token_row)])
    with pytest.raises(HTTPException) as exc:
        call_route(
            auth.confirm_password_reset,
            make_request("/api/auth/password-reset/confirm"),
            PasswordResetConfirm(token="y" * 64, new_password="another-long-password"),
            Response(),
            db,
        )
    assert exc.value.status_code == 400
    assert db.commits == 0


def test_password_reset_schemas_reject_invalid_email_and_short_password():
    with pytest.raises(Exception):
        PasswordResetRequest(email="not-an-email")
    with pytest.raises(Exception):
        PasswordResetConfirm(token="x" * 40, new_password="short")
