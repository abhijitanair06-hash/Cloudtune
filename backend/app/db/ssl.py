"""Resolve whether CloudTune should require TLS for a PostgreSQL connection."""

from sqlalchemy.engine import make_url


_LOOPBACK_HOSTS = {None, "", "localhost", "127.0.0.1", "::1"}
_VALID_SSL_MODES = {"auto", "require", "disable"}


def database_ssl_connect_args(database_url: str, mode: str = "auto") -> dict:
    """Return asyncpg connect args for the selected PostgreSQL TLS policy.

    auto keeps local development simple and requires TLS for non-loopback
    hosts. disable is intended only for a trusted private container network
    such as the bundled Compose PostgreSQL service. require always enables
    PostgreSQL TLS.
    """
    normalized_mode = (mode or "auto").strip().lower()
    if normalized_mode not in _VALID_SSL_MODES:
        raise ValueError("DATABASE_SSL_MODE must be auto, require or disable")
    if normalized_mode == "require":
        return {"ssl": "require"}
    if normalized_mode == "disable":
        return {}

    host = make_url(database_url).host
    return {} if host in _LOOPBACK_HOSTS else {"ssl": "require"}
