from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.api.routes.smart_playlists import (
    SmartPlaylistCreate,
    SmartPlaylistRules,
    SmartPlaylistUpdate,
    build_smart_playlist_tracks,
    router,
)


def _song(song_id, title, artist, genre, year, created_at=None):
    return SimpleNamespace(
        id=song_id,
        title=title,
        artist=artist,
        album="Album",
        genre=genre,
        year=year,
        duration_seconds=210,
        created_at=created_at or datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def test_smart_playlist_rules_normalize_filters_and_apply_defaults():
    rules = SmartPlaylistRules(
        genre="  SYNTHWAVE ",
        artist_contains="  Artist   A ",
        year_from=2000,
        year_to=2020,
    )

    assert rules.genre == "SYNTHWAVE"
    assert rules.artist_contains == "Artist A"
    assert rules.sort_by == "recently_added"
    assert rules.limit == 100


@pytest.mark.parametrize(
    "values",
    [
        {"year_from": 2020, "year_to": 2000},
        {"only_unplayed": True, "min_plays": 2},
        {"only_unplayed": True, "played_within_days": 14},
    ],
)
def test_smart_playlist_rules_reject_conflicting_filters(values):
    with pytest.raises(ValidationError):
        SmartPlaylistRules(**values)


def test_smart_playlist_names_are_trimmed_and_updates_need_a_change():
    created = SmartPlaylistCreate(name="  Late   Night ", rules=SmartPlaylistRules(genre="Ambient"))
    assert created.name == "Late Night"

    with pytest.raises(ValidationError):
        SmartPlaylistCreate(name="  ")

    with pytest.raises(ValidationError):
        SmartPlaylistUpdate()


def test_smart_playlist_filters_by_genre_artist_year_and_minimum_plays():
    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    songs = [
        _song(1, "A Night", "Artist A", "Synthwave", 2010),
        _song(2, "B Morning", "Artist B", "Synthwave", 2012),
        _song(3, "C Ambient", "Artist A", "Ambient", 2010),
        _song(4, "D Old", "Artist A", "Synthwave", 1990),
    ]
    stats = {
        1: {"plays": 4, "listened_seconds": 600, "last_played_at": now - timedelta(days=1)},
        2: {"plays": 1, "listened_seconds": 90, "last_played_at": now - timedelta(days=2)},
        3: {"plays": 8, "listened_seconds": 900, "last_played_at": now - timedelta(days=1)},
    }

    result = build_smart_playlist_tracks(
        songs,
        stats,
        {
            "genre": "synth",
            "artist_contains": "artist a",
            "year_from": 2000,
            "year_to": 2020,
            "min_plays": 2,
            "sort_by": "most_played",
            "limit": 10,
        },
        now=now,
    )

    assert [item["id"] for item in result] == [1]
    assert result[0]["play_count"] == 4


def test_smart_playlist_can_follow_unplayed_tracks_as_library_grows():
    songs = [
        _song(1, "Played Pop", "Artist A", "Pop", 2020),
        _song(2, "Unplayed Pop", "Artist B", "Pop", 2021),
        _song(3, "Unplayed Rock", "Artist C", "Rock", 2022),
    ]
    stats = {1: {"plays": 1, "listened_seconds": 120}}

    result = build_smart_playlist_tracks(
        songs,
        stats,
        {"genre": "pop", "only_unplayed": True, "sort_by": "title"},
    )

    assert [item["id"] for item in result] == [2]


def test_recently_added_sort_handles_naive_and_aware_timestamps_together():
    songs = [
        _song(1, "Older", "Artist A", "Pop", 2020, datetime(2025, 1, 1)),
        _song(2, "Newer", "Artist B", "Pop", 2021, datetime(2026, 1, 1, tzinfo=timezone.utc)),
    ]

    result = build_smart_playlist_tracks(
        songs,
        {},
        {"sort_by": "recently_added"},
    )

    assert [item["id"] for item in result] == [2, 1]


def test_smart_playlist_name_index_is_case_insensitive_and_unique():
    from app.models.smart_playlist import SmartPlaylist

    matching = [
        index for index in SmartPlaylist.__table__.indexes
        if index.name == "uq_smart_playlists_user_name_ci"
    ]

    assert len(matching) == 1
    assert matching[0].unique is True


def test_smart_playlist_recent_play_filter_excludes_old_and_unplayed_songs():
    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    songs = [
        _song(1, "Recent", "Artist A", "Pop", 2020),
        _song(2, "Old", "Artist B", "Pop", 2021),
        _song(3, "Never", "Artist C", "Pop", 2022),
    ]
    stats = {
        1: {"plays": 1, "last_played_at": now - timedelta(days=2)},
        2: {"plays": 2, "last_played_at": now - timedelta(days=40)},
    }

    result = build_smart_playlist_tracks(
        songs,
        stats,
        {"played_within_days": 7, "sort_by": "recently_played"},
        now=now,
    )

    assert [item["id"] for item in result] == [1]


def test_smart_playlist_router_registers_crud_and_dynamic_tracks():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/library/smart-playlists", "GET") in registered
    assert ("/api/library/smart-playlists", "POST") in registered
    assert ("/api/library/smart-playlists/{playlist_id}", "PATCH") in registered
    assert ("/api/library/smart-playlists/{playlist_id}", "DELETE") in registered
    assert ("/api/library/smart-playlists/{playlist_id}/tracks", "GET") in registered
