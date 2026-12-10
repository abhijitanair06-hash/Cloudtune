import asyncio

import pytest
from fastapi import HTTPException

from app.api.routes.health_readiness import (
    _database_probe,
    _storage_configuration_present,
    liveness_probe,
    readiness_probe,
    router,
)


class _FakeDatabase:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = 0

    async def execute(self, statement):
        self.calls += 1
        if self.fail:
            raise RuntimeError("simulated database failure")
        return 1


def test_liveness_probe_is_independent_from_database_and_storage():
    assert asyncio.run(liveness_probe()) == {"status": "alive"}


def test_database_probe_reports_success_without_exposing_query_results():
    database = _FakeDatabase()

    result = asyncio.run(_database_probe(database))

    assert result is True
    assert database.calls == 1


def test_database_probe_swallows_provider_error_without_leaking_it():
    database = _FakeDatabase(fail=True)

    result = asyncio.run(_database_probe(database))

    assert result is False
    assert database.calls == 1


def test_storage_configuration_checks_validated_settings_presence_only():
    assert _storage_configuration_present(
        "https://project-ref.supabase.co",
        "server-side-placeholder-value",
    ) is True
    assert _storage_configuration_present("", "server-side-placeholder-value") is False
    assert _storage_configuration_present("https://project-ref.supabase.co", "") is False


def test_readiness_returns_ready_only_when_database_and_storage_are_configured(monkeypatch):
    from app.api.routes import health_readiness

    monkeypatch.setattr(health_readiness.settings, "supabase_url", "https://project-ref.supabase.co")
    monkeypatch.setattr(health_readiness.settings, "supabase_key", "server-side-placeholder-value")

    result = asyncio.run(readiness_probe(db=_FakeDatabase()))

    assert result == {
        "status": "ready",
        "checks": {
            "database": "ok",
            "storage_configuration": "present",
        },
    }


def test_readiness_returns_503_without_required_storage_configuration(monkeypatch):
    from app.api.routes import health_readiness

    monkeypatch.setattr(health_readiness.settings, "supabase_url", "")
    monkeypatch.setattr(health_readiness.settings, "supabase_key", "")

    with pytest.raises(HTTPException) as error:
        asyncio.run(readiness_probe(db=_FakeDatabase()))

    assert error.value.status_code == 503
    assert error.value.detail["code"] == "dependencies_not_ready"


def test_readiness_returns_503_when_database_is_unavailable(monkeypatch):
    from app.api.routes import health_readiness

    monkeypatch.setattr(health_readiness.settings, "supabase_url", "https://project-ref.supabase.co")
    monkeypatch.setattr(health_readiness.settings, "supabase_key", "server-side-placeholder-value")

    with pytest.raises(HTTPException) as error:
        asyncio.run(readiness_probe(db=_FakeDatabase(fail=True)))

    assert error.value.status_code == 503
    assert error.value.detail["checks"]["database"] == "unavailable"


def test_health_probe_routes_are_registered():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/healthz/live", "GET") in registered
    assert ("/api/healthz/ready", "GET") in registered
