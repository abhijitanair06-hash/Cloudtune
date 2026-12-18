"""Verify a clean PostgreSQL database has the complete CloudTune schema.

This integration test is skipped during local runs unless an explicitly
disposable CLOUDTUNE_TEST_DATABASE_URL is provided. CI supplies an ephemeral
PostgreSQL service and applies Alembic before running pytest.
"""
import asyncio
import os

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine


EXPECTED_HEAD = "0010_password_reset_tokens"
REQUIRED_TABLES = {
    "users",
    "songs",
    "listening_sessions",
    "playback_states",
    "user_devices",
    "auth_sessions",
    "smart_playlists",
    "recommendation_feedback",
    "security_events",
    "password_reset_tokens",
}


def test_postgresql_schema_is_at_current_alembic_head():
    database_url = os.getenv("CLOUDTUNE_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("CLOUDTUNE_TEST_DATABASE_URL is not configured")

    async def inspect_schema():
        engine = create_async_engine(database_url, pool_pre_ping=True)
        try:
            async with engine.connect() as connection:
                table_names = await connection.run_sync(
                    lambda sync_connection: set(
                        inspect(sync_connection).get_table_names()
                    )
                )
                version_result = await connection.execute(
                    text("SELECT version_num FROM alembic_version")
                )
                revision = version_result.scalar_one()

                security_indexes = await connection.run_sync(
                    lambda sync_connection: {
                        item["name"]
                        for item in inspect(sync_connection).get_indexes("security_events")
                    }
                )
                security_foreign_keys = await connection.run_sync(
                    lambda sync_connection: inspect(sync_connection).get_foreign_keys(
                        "security_events"
                    )
                )
                reset_indexes = await connection.run_sync(
                    lambda sync_connection: {
                        item["name"]
                        for item in inspect(sync_connection).get_indexes("password_reset_tokens")
                    }
                )
                reset_foreign_keys = await connection.run_sync(
                    lambda sync_connection: inspect(sync_connection).get_foreign_keys(
                        "password_reset_tokens"
                    )
                )
                reset_columns = await connection.run_sync(
                    lambda sync_connection: {
                        item["name"]
                        for item in inspect(sync_connection).get_columns("password_reset_tokens")
                    }
                )
                return (
                    table_names,
                    revision,
                    security_indexes,
                    security_foreign_keys,
                    reset_indexes,
                    reset_foreign_keys,
                    reset_columns,
                )
        finally:
            await engine.dispose()

    (
        table_names,
        revision,
        security_indexes,
        security_foreign_keys,
        reset_indexes,
        reset_foreign_keys,
        reset_columns,
    ) = asyncio.run(inspect_schema())

    assert REQUIRED_TABLES.issubset(table_names)
    assert revision == EXPECTED_HEAD
    assert "ix_security_events_user_created" in security_indexes
    assert any(
        item.get("constrained_columns") == ["user_id"]
        and item.get("referred_table") == "users"
        and item.get("options", {}).get("ondelete") == "SET NULL"
        for item in security_foreign_keys
    )

    assert {"token_hash", "created_at", "expires_at", "used_at"}.issubset(reset_columns)
    assert {
        "ix_password_reset_tokens_user_active",
        "ix_password_reset_tokens_user_created",
        "ix_password_reset_tokens_expires_at",
    }.issubset(reset_indexes)
    assert any(
        item.get("constrained_columns") == ["user_id"]
        and item.get("referred_table") == "users"
        and item.get("options", {}).get("ondelete") == "CASCADE"
        for item in reset_foreign_keys
    )
