import math
import re
from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.jwt import get_current_user
from app.db.database import get_db
from app.models.library import Favorite
from app.models.recommendation import ListeningSession
from app.models.recommendation_feedback import RecommendationFeedback
from app.models.song import Song


router = APIRouter(prefix="/api/recommendations", tags=["Personal Recommendations"])


class ListeningStart(BaseModel):
    session_key: str = Field(min_length=16, max_length=64)
    song_id: int = Field(gt=0)


class ListeningProgress(BaseModel):
    listened_seconds: float = Field(ge=0, le=86400)
    last_position_seconds: float = Field(ge=0, le=86400)
    completed: bool = False
    skipped: bool = False


class RecommendationFeedbackInput(BaseModel):
    sentiment: Literal["like", "dislike"]


def _user_id(current_user: dict) -> int:
    return int(current_user["user_id"])


def _normalise(value: str | None) -> str:
    value = re.sub(r"\s+", " ", (value or "").strip().lower())
    if not value or value in {
        "unknown", "unknown artist", "various artists", "n/a", "none", "null"
    }:
        return ""
    if value.startswith("recovered track"):
        return ""
    return value


def _safe_weight(stats: dict) -> float:
    plays = max(1, stats["plays"])
    repeats = max(0, plays - 1)
    completion_rate = stats["completed"] / plays
    skip_rate = stats["skipped"] / plays
    average_listen = stats["listened_seconds"] / plays

    # Replays and completed listens count as stronger preference signals.
    score = (
        0.7
        + math.log1p(repeats) * 1.55
        + completion_rate * 1.15
        + min(average_listen / 120.0, 1.0) * 0.45
        - skip_rate * 0.75
    )
    return max(0.15, score)


def build_recommendation_feedback_signals(
    feedback_rows: list[RecommendationFeedback],
    songs_by_id: dict[int, Song],
) -> dict:
    """Build account-local artist/genre boosts and dislikes from explicit votes."""
    artist_boosts: dict[str, float] = defaultdict(float)
    genre_boosts: dict[str, float] = defaultdict(float)
    disliked_artists: set[str] = set()
    disliked_genres: set[str] = set()
    rated_song_ids: set[int] = set()
    liked_count = 0
    disliked_count = 0

    for feedback in feedback_rows:
        song_id = int(feedback.song_id)
        rated_song_ids.add(song_id)
        song = songs_by_id.get(song_id)
        if song is None:
            continue

        artist = _normalise(song.artist)
        genre = _normalise(song.genre)
        if feedback.sentiment == "like":
            liked_count += 1
            if artist:
                artist_boosts[artist] += 2.0
            if genre:
                genre_boosts[genre] += 2.0
        elif feedback.sentiment == "dislike":
            disliked_count += 1
            if artist:
                disliked_artists.add(artist)
            if genre:
                disliked_genres.add(genre)

    return {
        "artist_boosts": dict(artist_boosts),
        "genre_boosts": dict(genre_boosts),
        "disliked_artists": disliked_artists,
        "disliked_genres": disliked_genres,
        "rated_song_ids": rated_song_ids,
        "liked_count": liked_count,
        "disliked_count": disliked_count,
    }


@router.post("/listening/start")
async def start_listening_session(
    payload: ListeningStart,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Record a play of any song currently available in CloudTune's catalogue."""
    user_id = _user_id(current_user)

    song_result = await db.execute(
        select(Song).where(
            Song.id == payload.song_id,
            Song.uploaded_by == user_id,
            Song.is_deleted.is_(False),
        )
    )
    song = song_result.scalar_one_or_none()
    if song is None:
        raise HTTPException(status_code=404, detail="Song not found in the cloud catalogue")

    existing_result = await db.execute(
        select(ListeningSession).where(
            ListeningSession.user_id == user_id,
            ListeningSession.session_key == payload.session_key,
        )
    )
    existing = existing_result.scalar_one_or_none()
    if existing is not None:
        if existing.song_id != payload.song_id:
            raise HTTPException(status_code=409, detail="That listening session is already assigned to another song")
        return {"status": "success", "session_key": payload.session_key, "created": False}

    db.add(ListeningSession(
        session_key=payload.session_key,
        user_id=user_id,
        song_id=payload.song_id,
    ))
    await db.commit()
    return {"status": "success", "session_key": payload.session_key, "created": True}


@router.put("/listening/{session_key}")
async def update_listening_session(
    session_key: str,
    payload: ListeningProgress,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_id = _user_id(current_user)
    result = await db.execute(
        select(ListeningSession).where(
            ListeningSession.user_id == user_id,
            ListeningSession.session_key == session_key,
        )
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Listening session not found")

    # The client sends cumulative values. Max/OR updates make retries safe.
    session.listened_seconds = max(
        float(session.listened_seconds or 0),
        float(payload.listened_seconds),
    )
    session.last_position_seconds = float(payload.last_position_seconds)
    session.completed = bool(session.completed or payload.completed)
    session.skipped = bool(session.skipped or payload.skipped)
    await db.commit()
    return {
        "status": "success",
        "listened_seconds": session.listened_seconds,
        "completed": session.completed,
        "skipped": session.skipped,
    }


@router.put("/feedback/{song_id}")
async def save_recommendation_feedback(
    song_id: int,
    payload: RecommendationFeedbackInput,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save an explicit preference for one track in the user's own catalogue."""
    user_id = _user_id(current_user)
    song_result = await db.execute(
        select(Song).where(
            Song.id == song_id,
            Song.uploaded_by == user_id,
            Song.is_deleted.is_(False),
        )
    )
    if song_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Song not found in your library")

    result = await db.execute(
        select(RecommendationFeedback).where(
            RecommendationFeedback.user_id == user_id,
            RecommendationFeedback.song_id == song_id,
        )
    )
    feedback = result.scalar_one_or_none()
    if feedback is None:
        feedback = RecommendationFeedback(
            user_id=user_id,
            song_id=song_id,
            sentiment=payload.sentiment,
        )
        db.add(feedback)
    else:
        feedback.sentiment = payload.sentiment

    try:
        await db.commit()
    except IntegrityError:
        # A second tab may submit feedback for the same song at the same time.
        await db.rollback()
        result = await db.execute(
            select(RecommendationFeedback).where(
                RecommendationFeedback.user_id == user_id,
                RecommendationFeedback.song_id == song_id,
            )
        )
        feedback = result.scalar_one_or_none()
        if feedback is None:
            raise HTTPException(status_code=409, detail="Feedback changed. Refresh and try again.")
        feedback.sentiment = payload.sentiment
        await db.commit()

    return {"status": "success", "song_id": song_id, "sentiment": payload.sentiment}


@router.delete("/feedback/{song_id}")
async def clear_recommendation_feedback(
    song_id: int,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_id = _user_id(current_user)
    result = await db.execute(
        select(RecommendationFeedback).where(
            RecommendationFeedback.user_id == user_id,
            RecommendationFeedback.song_id == song_id,
        )
    )
    feedback = result.scalar_one_or_none()
    if feedback is not None:
        await db.delete(feedback)
        await db.commit()
    return {"status": "success", "song_id": song_id, "cleared": feedback is not None}


@router.get("/feedback")
async def list_recommendation_feedback(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_id = _user_id(current_user)
    result = await db.execute(
        select(RecommendationFeedback, Song)
        .join(Song, Song.id == RecommendationFeedback.song_id)
        .where(
            RecommendationFeedback.user_id == user_id,
            Song.uploaded_by == user_id,
        )
        .order_by(RecommendationFeedback.updated_at.desc(), RecommendationFeedback.id.desc())
        .limit(limit)
    )
    return [
        {
            "song_id": song.id,
            "title": song.title,
            "artist": song.artist,
            "sentiment": feedback.sentiment,
            "updated_at": feedback.updated_at.isoformat() if feedback.updated_at else None,
        }
        for feedback, song in result.all()
    ]


@router.get("/for-you")
async def get_personal_recommendations(
    limit: int = Query(default=12, ge=1, le=30),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Rank unheard tracks in the current user's private library from personal
    replay signals, favorites, and artist/genre affinity. No other user's
    listening history is queried or exposed.
    """
    user_id = _user_id(current_user)

    songs_result = await db.execute(
        select(Song)
        .where(Song.uploaded_by == user_id, Song.is_deleted.is_(False))
        .order_by(Song.id.desc())
    )
    catalogue = songs_result.scalars().all()

    session_result = await db.execute(
        select(ListeningSession).where(ListeningSession.user_id == user_id)
    )
    sessions = session_result.scalars().all()

    # Aggregate this user's listening sessions only.
    user_stats: dict[int, dict] = {}
    for item in sessions:
        sid = int(item.song_id)
        stats = user_stats.setdefault(
            sid,
            {"plays": 0, "completed": 0, "skipped": 0, "listened_seconds": 0.0},
        )
        stats["plays"] += 1
        stats["completed"] += int(bool(item.completed))
        stats["skipped"] += int(bool(item.skipped))
        stats["listened_seconds"] += float(item.listened_seconds or 0)
    heard_ids = set(user_stats)

    favorites_result = await db.execute(
        select(Favorite.song_id).where(Favorite.user_id == user_id)
    )
    favorite_ids = {int(song_id) for song_id in favorites_result.scalars().all()}

    feedback_result = await db.execute(
        select(RecommendationFeedback).where(RecommendationFeedback.user_id == user_id)
    )
    feedback_signals = build_recommendation_feedback_signals(
        feedback_result.scalars().all(),
        {int(song.id): song for song in catalogue},
    )

    # Build preference signals from tracks the user actually listens to.
    artist_affinity: dict[str, float] = defaultdict(float)
    genre_affinity: dict[str, float] = defaultdict(float)
    seed_weights: dict[int, float] = {}

    song_by_id = {int(song.id): song for song in catalogue}
    completed_plays = 0
    skipped_plays = 0
    repeat_plays = 0

    for song_id, stats in user_stats.items():
        seed_weights[song_id] = _safe_weight(stats)
        repeat_plays += max(0, stats["plays"] - 1)
        completed_plays += stats["completed"]
        skipped_plays += stats["skipped"]

        song = song_by_id.get(song_id)
        if song is None:
            continue
        weight = seed_weights[song_id]
        artist = _normalise(song.artist)
        genre = _normalise(song.genre)
        if artist:
            artist_affinity[artist] += weight
        if genre:
            genre_affinity[genre] += weight

    # Explicit likes strengthen artist/genre affinity; dislikes are applied
    # as a modest penalty to candidates from those artists or genres.
    for artist, weight in feedback_signals["artist_boosts"].items():
        artist_affinity[artist] += weight
    for genre, weight in feedback_signals["genre_boosts"].items():
        genre_affinity[genre] += weight

    # Favorites are a positive signal, even when their replay history is small.
    for song_id in favorite_ids:
        song = song_by_id.get(song_id)
        if song is None:
            continue
        artist = _normalise(song.artist)
        genre = _normalise(song.genre)
        if artist:
            artist_affinity[artist] += 1.5
        if genre:
            genre_affinity[genre] += 1.5

    max_artist = max(artist_affinity.values(), default=0.0)
    max_genre = max(genre_affinity.values(), default=0.0)
    heard_or_saved = heard_ids | favorite_ids | feedback_signals["rated_song_ids"]
    unheard = [
        song for song in catalogue
        if int(song.id) not in heard_or_saved
    ]

    ranked = []
    for song in unheard:
        song_id = int(song.id)
        artist = _normalise(song.artist)
        genre = _normalise(song.genre)
        artist_score = (artist_affinity.get(artist, 0.0) / max_artist) if artist and max_artist else 0.0
        genre_score = (genre_affinity.get(genre, 0.0) / max_genre) if genre and max_genre else 0.0
        artist_disliked = artist in feedback_signals["disliked_artists"] if artist else False
        genre_disliked = genre in feedback_signals["disliked_genres"] if genre else False
        penalty = (0.30 if artist_disliked else 0.0) + (0.20 if genre_disliked else 0.0)
        score = max(0.0, artist_score * 0.55 + genre_score * 0.45 - penalty)
        contributors = [
            (artist_score * 0.55, "artist"),
            (genre_score * 0.45, "genre"),
        ]
        strongest = max(contributors)[1]
        if artist_disliked or genre_disliked:
            reason = "Adjusted down because you asked for less from a similar artist or genre."
        elif strongest == "artist" and artist_score > 0:
            reason = "Same artist as a track you come back to or liked."
        elif strongest == "genre" and genre_score > 0:
            reason = "Matches a genre you tend to listen to or liked."
        else:
            reason = "An unheard track from your cloud catalogue."

        ranked.append({
            "id": song_id,
            "title": song.title,
            "artist": song.artist,
            "album": song.album,
            "genre": song.genre,
            "score": round(score, 4),
            "reason": reason,
            "artist_match": round(artist_score, 3),
            "genre_match": round(genre_score, 3),
        })

    ranked.sort(key=lambda item: (item["score"], item["id"]), reverse=True)
    recommendations = ranked[:limit]

    total_plays = sum(stats["plays"] for stats in user_stats.values())
    stats_summary = {
        "catalogue_tracks": len(catalogue),
        "heard_tracks": len(heard_ids),
        "unheard_available": len(unheard),
        "plays_recorded": total_plays,
        "repeat_plays": repeat_plays,
        "completed_plays": completed_plays,
        "skipped_plays": skipped_plays,
        "tracks_replayed": sum(1 for stats in user_stats.values() if stats["plays"] > 1),
        "recommendation_likes": feedback_signals["liked_count"],
        "recommendation_dislikes": feedback_signals["disliked_count"],
    }

    if not catalogue:
        message = "The cloud catalogue is empty. Add tracks to CloudTune to start discovering music."
    elif not recommendations:
        message = "You've heard every track currently available in the cloud catalogue. Add more tracks to discover new music."
    elif not user_stats:
        message = "Your discovery feed is ready. Play songs in CloudTune and your future recommendations will learn from replays, finishes, skips and favorites."
    else:
        message = "Ranked from your own replay habits, listening time, completions, skips, favorites, and artist/genre affinity in your library."

    return {
        "recommendations": recommendations,
        "stats": stats_summary,
        "message": message,
    }
