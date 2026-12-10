from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.api.routes.statistics import build_listening_overview, router


def _row(song_id, title, artist, genre, seconds, started_at, completed=False, skipped=False):
    song = SimpleNamespace(
        id=song_id,
        title=title,
        artist=artist,
        genre=genre,
    )
    session = SimpleNamespace(
        song_id=song_id,
        listened_seconds=seconds,
        started_at=started_at,
        completed=completed,
        skipped=skipped,
    )
    return session, song


def test_listening_overview_aggregates_only_the_supplied_account_rows():
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    rows = [
        _row(1, "Night Drive", "Artist A", "Synthwave", 120, now, completed=True),
        _row(2, "Blue Hour", "Artist A", "Ambient", 60, now - timedelta(days=1), skipped=True),
        _row(1, "Night Drive", "Artist A", "Synthwave", 90, now - timedelta(days=2)),
    ]

    result = build_listening_overview(rows, days=7, now=now)

    assert result["summary"]["total_plays"] == 3
    assert result["summary"]["listening_seconds"] == 270
    assert result["summary"]["listening_hours"] == 0.08
    assert result["summary"]["unique_tracks"] == 2
    assert result["summary"]["unique_artists"] == 1
    assert result["summary"]["unique_genres"] == 2
    assert result["summary"]["completed_plays"] == 1
    assert result["summary"]["skipped_plays"] == 1
    assert result["top_artists"][0]["artist"] == "Artist A"
    assert result["top_artists"][0]["plays"] == 3
    assert result["top_tracks"][0]["id"] == 1
    assert len(result["daily"]) == 7
    assert result["recent_plays"][0]["title"] == "Night Drive"


def test_listening_overview_handles_an_empty_history_without_fake_totals():
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)

    result = build_listening_overview([], days=7, now=now)

    assert result["summary"]["total_plays"] == 0
    assert result["summary"]["listening_seconds"] == 0
    assert result["summary"]["unique_tracks"] == 0
    assert result["top_artists"] == []
    assert result["top_tracks"] == []
    assert len(result["daily"]) == 7
    assert all(day["seconds"] == 0 for day in result["daily"])


def test_statistics_router_registers_private_overview_endpoint():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/statistics/overview", "GET") in registered
