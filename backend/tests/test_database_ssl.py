import pytest

from app.db.ssl import database_ssl_connect_args


LOCAL_URL = "postgresql+asyncpg://cloudtune:password@localhost:5432/cloudtune"
REMOTE_URL = "postgresql+asyncpg://cloudtune:password@db.example.test:5432/cloudtune"
COMPOSE_URL = "postgresql+asyncpg://cloudtune:password@postgres:5432/cloudtune"


def test_auto_ssl_mode_disables_tls_only_for_loopback_hosts():
    assert database_ssl_connect_args(LOCAL_URL, "auto") == {}
    assert database_ssl_connect_args(REMOTE_URL, "auto") == {"ssl": "require"}
    assert database_ssl_connect_args(COMPOSE_URL, "auto") == {"ssl": "require"}


def test_explicit_require_mode_always_uses_tls():
    assert database_ssl_connect_args(LOCAL_URL, "require") == {"ssl": "require"}
    assert database_ssl_connect_args(REMOTE_URL, "require") == {"ssl": "require"}


def test_explicit_disable_mode_only_changes_the_driver_connect_args():
    assert database_ssl_connect_args(LOCAL_URL, "disable") == {}
    assert database_ssl_connect_args(COMPOSE_URL, "disable") == {}


def test_invalid_ssl_mode_is_rejected():
    with pytest.raises(ValueError, match="DATABASE_SSL_MODE"):
        database_ssl_connect_args(REMOTE_URL, "preferred")
