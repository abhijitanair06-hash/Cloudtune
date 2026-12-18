import asyncio
from types import SimpleNamespace

import pytest
from fastapi import Response

from app.api.routes.users import rename_my_username
from app.core.jwt import AUTH_SESSION_MAX_AGE_SECONDS
from app.schemas.user import UsernameUpdate


class _FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class _FakeDatabase:
    def __init__(self, user):
        self.results = [_FakeResult(user), _FakeResult(None)]

    async def execute(self, _statement):
        return self.results.pop(0)

    async def commit(self):
        return None

    async def refresh(self, _user):
        return None


def test_fastapi_application_imports_all_routes():
    from app.main import app

    registered = {
        (route.path, method)
        for route in app.routes
        for method in (route.methods or set())
    }

    assert ("/api/healthz/ready", "GET") in registered
    assert ("/api/users/me/username", "PATCH") in registered


def test_username_rename_preserves_the_revocable_session(monkeypatch):
    from app.api.routes import users

    user = SimpleNamespace(id=7, username="old-name", email="ace@example.test")
    database = _FakeDatabase(user)
    token_payload = {}

    def fake_create_access_token(data):
        token_payload.update(data)
        return "test-signed-token"

    monkeypatch.setattr(users, "create_access_token", fake_create_access_token)
    monkeypatch.setattr(users.settings, "environment", "test")

    response = Response()
    current_user = {
        "user_id": 7,
        "username": "old-name",
        "session_id": "current-revocable-session",
    }

    async def rename():
        return await rename_my_username(
            UsernameUpdate(username="new-name"),
            response,
            current_user,
            database,
        )

    result = asyncio.run(rename())

    assert result["username"] == "new-name"
    assert token_payload == {
        "sub": "7",
        "username": "new-name",
        "sid": "current-revocable-session",
    }
    cookie = response.headers["set-cookie"]
    assert f"max-age={AUTH_SESSION_MAX_AGE_SECONDS}" in cookie.lower()
    assert "httponly" in cookie.lower()
