from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.routes.library import (
    PlaylistCreate,
    PlaylistCoverUpdate,
    PlaylistOrder,
    PlaylistRename,
    _apply_playlist_order,
    router,
)


def test_playlist_names_trim_and_collapse_whitespace():
    payload = PlaylistCreate(name="  Late   Night   Drive  ")
    assert payload.name == "Late Night Drive"

    renamed = PlaylistRename(name=" Focus   Flow ")
    assert renamed.name == "Focus Flow"


@pytest.mark.parametrize("name", ["", "   ", " " * 20])
def test_playlist_names_cannot_be_blank(name):
    with pytest.raises(ValidationError):
        PlaylistCreate(name=name)


def test_playlist_order_accepts_an_empty_playlist():
    assert PlaylistOrder(song_ids=[]).song_ids == []


def test_playlist_order_rejects_duplicate_and_non_positive_ids():
    with pytest.raises(ValidationError):
        PlaylistOrder(song_ids=[1, 2, 1])

    with pytest.raises(ValidationError):
        PlaylistOrder(song_ids=[1, 0])


def test_playlist_order_updates_positions_from_the_requested_permutation():
    tracks = [
        SimpleNamespace(song_id=10, position=0),
        SimpleNamespace(song_id=20, position=1),
        SimpleNamespace(song_id=30, position=2),
    ]

    result = _apply_playlist_order(tracks, [30, 10, 20])

    assert result == [30, 10, 20]
    assert {track.song_id: track.position for track in tracks} == {
        10: 1,
        20: 2,
        30: 0,
    }


@pytest.mark.parametrize("requested_ids", [[10, 20], [10, 20, 40], [10, 10, 30]])
def test_playlist_order_rejects_partial_or_stale_lists_without_mutating_rows(requested_ids):
    tracks = [
        SimpleNamespace(song_id=10, position=0),
        SimpleNamespace(song_id=20, position=1),
        SimpleNamespace(song_id=30, position=2),
    ]

    with pytest.raises(HTTPException) as error:
        _apply_playlist_order(tracks, requested_ids)

    assert error.value.status_code == 409
    assert [track.position for track in tracks] == [0, 1, 2]


def test_playlist_cover_update_accepts_a_library_song_or_clear_request():
    assert PlaylistCoverUpdate(cover_song_id=27).cover_song_id == 27
    assert PlaylistCoverUpdate(cover_song_id=None).cover_song_id is None


def test_playlist_cover_update_rejects_non_positive_song_ids():
    with pytest.raises(ValidationError):
        PlaylistCoverUpdate(cover_song_id=0)


def test_library_router_registers_rename_and_reorder_routes():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/library/playlists/{playlist_id}", "PATCH") in registered
    assert ("/api/library/playlists/{playlist_id}/tracks/order", "PUT") in registered
    assert ("/api/library/playlists/{playlist_id}/cover", "PUT") in registered
