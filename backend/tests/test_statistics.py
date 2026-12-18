from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.api.routes.statistics import build_listening_overview, build_yearly_recap, router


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



def test_yearly_recap_groups_months_and_uses_only_the_requested_year():
    dec_2025 = datetime(2025, 12, 30, 10, 0, tzinfo=timezone.utc)
    jan_2026 = datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)
    mar_2026 = datetime(2026, 3, 12, 12, 0, tzinfo=timezone.utc)
    rows = [
        _row(1, "Old year", "Artist A", "Pop", 999, dec_2025),
        _row(2, "January hit", "Artist B", "Rock", 120, jan_2026, completed=True),
        _row(3, "March hit", "Artist B", "Rock", 240, mar_2026),
    ]

    result = build_yearly_recap(rows[1:], 2026)

    assert result["year"] == 2026
    assert result["summary"]["total_plays"] == 2
    assert result["summary"]["listening_seconds"] == 360
    assert result["busiest_month"]["month"] == 3
    assert result["monthly"][0]["plays"] == 1
    assert result["monthly"][2]["listening_seconds"] == 240
    assert len(result["monthly"]) == 12
    assert "cannot be reconstructed" in result["message"]


def test_yearly_recap_handles_leap_year_and_empty_history():
    result = build_yearly_recap([], 2024)

    assert result["year"] == 2024
    assert result["summary"]["total_plays"] == 0
    assert len(result["monthly"]) == 12
    assert result["busiest_month"] is None
    assert "No tracked" in result["message"]


def test_statistics_router_registers_yearly_recap_endpoint():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/statistics/yearly", "GET") in registered
