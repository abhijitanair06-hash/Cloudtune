from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.api.routes.recommendations import (
    RecommendationFeedbackInput,
    build_recommendation_feedback_signals,
    router,
)


def test_recommendation_feedback_input_accepts_only_like_or_dislike():
    assert RecommendationFeedbackInput(sentiment="like").sentiment == "like"
    assert RecommendationFeedbackInput(sentiment="dislike").sentiment == "dislike"

    with pytest.raises(ValidationError):
        RecommendationFeedbackInput(sentiment="neutral")


def test_feedback_signals_boost_liked_metadata_and_mark_dislikes():
    songs = {
        1: SimpleNamespace(id=1, artist="Artist A", genre="Synthwave"),
        2: SimpleNamespace(id=2, artist="Artist B", genre="Ambient"),
        3: SimpleNamespace(id=3, artist="Artist A", genre="Synthwave"),
    }
    feedback = [
        SimpleNamespace(song_id=1, sentiment="like"),
        SimpleNamespace(song_id=2, sentiment="dislike"),
        SimpleNamespace(song_id=3, sentiment="like"),
    ]

    signals = build_recommendation_feedback_signals(feedback, songs)

    assert signals["artist_boosts"]["artist a"] == 4.0
    assert signals["genre_boosts"]["synthwave"] == 4.0
    assert signals["disliked_artists"] == {"artist b"}
    assert signals["disliked_genres"] == {"ambient"}
    assert signals["rated_song_ids"] == {1, 2, 3}
    assert signals["liked_count"] == 2
    assert signals["disliked_count"] == 1


def test_feedback_for_removed_songs_is_not_used_as_a_metadata_signal():
    feedback = [SimpleNamespace(song_id=99, sentiment="like")]

    signals = build_recommendation_feedback_signals(feedback, {})

    assert signals["artist_boosts"] == {}
    assert signals["genre_boosts"] == {}
    assert signals["rated_song_ids"] == {99}
    assert signals["liked_count"] == 0


def test_recommendation_router_registers_private_feedback_actions():
    registered = {
        (route.path, method)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("/api/recommendations/feedback/{song_id}", "PUT") in registered
    assert ("/api/recommendations/feedback/{song_id}", "DELETE") in registered
    assert ("/api/recommendations/feedback", "GET") in registered
