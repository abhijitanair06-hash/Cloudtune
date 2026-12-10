from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.jwt import get_current_user
from app.db.database import get_db
from app.models.recommendation import ListeningSession
from app.models.smart_playlist import SmartPlaylist
from app.models.song import Song


router = APIRouter(
    prefix="/api/library/smart-playlists",
    tags=["Smart Playlists"],
)


class SmartPlaylistRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    genre: str | None = Field(default=None, min_length=1, max_length=100)
    artist_contains: str | None = Field(default=None, min_length=1, max_length=100)
    year_from: int | None = Field(default=None, ge=1900, le=2200)
    year_to: int | None = Field(default=None, ge=1900, le=2200)
    min_plays: int | None = Field(default=None, ge=1, le=100000)
    played_within_days: int | None = Field(default=None, ge=1, le=3650)
    only_unplayed: bool = False
    sort_by: Literal[
        "recently_added",
        "title",
        "year",
        "most_played",
        "longest_listened",
        "recently_played",
    ] = "recently_added"
    limit: int = Field(default=100, ge=1, le=500)

    @field_validator("genre", "artist_contains")
    @classmethod
    def clean_text_rule(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        return cleaned or None

    @model_validator(mode="after")
    def check_year_and_play_rules(self):
        if (
            self.year_from is not None
            and self.year_to is not None
            and self.year_from > self.year_to
        ):
            raise ValueError("year_from cannot be greater than year_to")
        if self.only_unplayed and (
            self.min_plays is not None or self.played_within_days is not None
        ):
            raise ValueError("only_unplayed cannot be combined with played filters")
        return self


class SmartPlaylistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    rules: SmartPlaylistRules = Field(default_factory=SmartPlaylistRules)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Smart playlist name cannot be blank")
        return cleaned


class SmartPlaylistUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    rules: SmartPlaylistRules | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Smart playlist name cannot be blank")
        return cleaned

    @model_validator(mode="after")
    def require_change(self):
        if self.name is None and self.rules is None:
            raise ValueError("Provide a new name or new rules")
        return self


def _user_id(current_user: dict) -> int:
    return int(current_user["user_id"])


def _smart_playlist_payload(playlist: SmartPlaylist) -> dict:
    return {
        "id": playlist.id,
        "name": playlist.name,
        "rules": playlist.rules or {},
        "created_at": playlist.created_at.isoformat() if playlist.created_at else None,
        "updated_at": playlist.updated_at.isoformat() if playlist.updated_at else None,
    }


def build_smart_playlist_tracks(
    songs: list[Song],
    play_stats: dict[int, dict],
    rules: dict,
    now: datetime | None = None,
) -> list[dict]:
    """Evaluate saved rules against one account's own non-deleted catalogue."""
    current = now or datetime.now(timezone.utc)
    genre_filter = str(rules.get("genre") or "").strip().casefold()
    artist_filter = str(rules.get("artist_contains") or "").strip().casefold()
    year_from = rules.get("year_from")
    year_to = rules.get("year_to")
    min_plays = rules.get("min_plays")
    played_within_days = rules.get("played_within_days")
    only_unplayed = bool(rules.get("only_unplayed", False))
    sort_by = rules.get("sort_by") or "recently_added"
    limit = min(500, max(1, int(rules.get("limit") or 100)))
    cutoff = current - timedelta(days=int(played_within_days)) if played_within_days else None

    matched = []
    for song in songs:
        song_id = int(song.id)
        stats = play_stats.get(song_id, {})
        plays = int(stats.get("plays", 0) or 0)
        listened_seconds = max(0.0, float(stats.get("listened_seconds", 0) or 0))
        last_played = stats.get("last_played_at")
        if last_played is not None and last_played.tzinfo is None:
            last_played = last_played.replace(tzinfo=timezone.utc)
        created_at = song.created_at
        if created_at is not None and created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)

        genre = (song.genre or "").casefold()
        artist = (song.artist or "").casefold()
        if genre_filter and genre_filter not in genre:
            continue
        if artist_filter and artist_filter not in artist:
            continue
        if year_from is not None and (song.year is None or int(song.year) < int(year_from)):
            continue
        if year_to is not None and (song.year is None or int(song.year) > int(year_to)):
            continue
        if only_unplayed and plays:
            continue
        if min_plays is not None and plays < int(min_plays):
            continue
        if cutoff is not None and (last_played is None or last_played < cutoff):
            continue

        matched.append({
            "id": song_id,
            "title": song.title,
            "artist": song.artist,
            "album": song.album,
            "genre": song.genre,
            "year": song.year,
            "duration_seconds": song.duration_seconds,
            "play_count": plays,
            "listened_seconds": round(listened_seconds, 1),
            "last_played_at": last_played.isoformat() if last_played else None,
            "_created_at": created_at,
            "_last_played": last_played,
        })

    if sort_by == "title":
        matched.sort(key=lambda item: (item["title"] or "").casefold())
    elif sort_by == "year":
        matched.sort(key=lambda item: (item["year"] is None, item["year"] or 0, (item["title"] or "").casefold()))
    elif sort_by == "most_played":
        matched.sort(key=lambda item: (item["play_count"], item["listened_seconds"], (item["title"] or "").casefold()), reverse=True)
    elif sort_by == "longest_listened":
        matched.sort(key=lambda item: (item["listened_seconds"], item["play_count"], (item["title"] or "").casefold()), reverse=True)
    elif sort_by == "recently_played":
        matched.sort(key=lambda item: (item["_last_played"] is not None, item["_last_played"] or datetime.min.replace(tzinfo=timezone.utc)), reverse=True)
    else:
        matched.sort(
            key=lambda item: (
                item["_created_at"] is not None,
                item["_created_at"] or datetime.min.replace(tzinfo=timezone.utc),
            ),
            reverse=True,
        )

    for item in matched:
        item.pop("_created_at", None)
        item.pop("_last_played", None)
    return matched[:limit]


async def _owned_smart_playlist(
    db: AsyncSession,
    playlist_id: int,
    user_id: int,
) -> SmartPlaylist:
    result = await db.execute(
        select(SmartPlaylist).where(
            SmartPlaylist.id == playlist_id,
            SmartPlaylist.user_id == user_id,
        )
    )
    playlist = result.scalar_one_or_none()
    if playlist is None:
        raise HTTPException(status_code=404, detail="Smart playlist not found")
    return playlist


@router.get("")
async def list_smart_playlists(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(SmartPlaylist)
        .where(SmartPlaylist.user_id == _user_id(current_user))
        .order_by(SmartPlaylist.updated_at.desc(), SmartPlaylist.id.desc())
    )
    return [_smart_playlist_payload(item) for item in result.scalars().all()]


@router.post("")
async def create_smart_playlist(
    payload: SmartPlaylistCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_id = _user_id(current_user)
    duplicate = await db.execute(
        select(SmartPlaylist.id).where(
            SmartPlaylist.user_id == user_id,
            func.lower(SmartPlaylist.name) == payload.name.casefold(),
        )
    )
    if duplicate.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="You already have a smart playlist with that name")

    playlist = SmartPlaylist(
        user_id=user_id,
        name=payload.name,
        rules=payload.rules.model_dump(exclude_none=True),
    )
    db.add(playlist)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="You already have a smart playlist with that name",
        )
    await db.refresh(playlist)
    return _smart_playlist_payload(playlist)


@router.patch("/{playlist_id}")
async def update_smart_playlist(
    playlist_id: int,
    payload: SmartPlaylistUpdate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_id = _user_id(current_user)
    playlist = await _owned_smart_playlist(db, playlist_id, user_id)

    if payload.name is not None:
        duplicate = await db.execute(
            select(SmartPlaylist.id).where(
                SmartPlaylist.user_id == user_id,
                SmartPlaylist.id != playlist.id,
                func.lower(SmartPlaylist.name) == payload.name.casefold(),
            )
        )
        if duplicate.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="You already have a smart playlist with that name")
        playlist.name = payload.name

    if payload.rules is not None:
        playlist.rules = payload.rules.model_dump(exclude_none=True)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="You already have a smart playlist with that name",
        )
    await db.refresh(playlist)
    return _smart_playlist_payload(playlist)


@router.delete("/{playlist_id}")
async def delete_smart_playlist(
    playlist_id: int,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    playlist = await _owned_smart_playlist(db, playlist_id, _user_id(current_user))
    await db.delete(playlist)
    await db.commit()
    return {"status": "success", "deleted_smart_playlist_id": playlist_id}


@router.get("/{playlist_id}/tracks")
async def get_smart_playlist_tracks(
    playlist_id: int,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_id = _user_id(current_user)
    playlist = await _owned_smart_playlist(db, playlist_id, user_id)

    songs_result = await db.execute(
        select(Song)
        .where(
            Song.uploaded_by == user_id,
            Song.is_deleted.is_(False),
        )
        .order_by(Song.created_at.desc(), Song.id.desc())
    )
    songs = songs_result.scalars().all()

    stats_result = await db.execute(
        select(
            ListeningSession.song_id,
            func.count(ListeningSession.id),
            func.coalesce(func.sum(ListeningSession.listened_seconds), 0.0),
            func.max(ListeningSession.started_at),
        )
        .where(ListeningSession.user_id == user_id)
        .group_by(ListeningSession.song_id)
    )
    play_stats = {
        int(song_id): {
            "plays": int(plays or 0),
            "listened_seconds": float(seconds or 0),
            "last_played_at": last_played,
        }
        for song_id, plays, seconds, last_played in stats_result.all()
    }

    rules = SmartPlaylistRules.model_validate(playlist.rules or {})
    tracks = build_smart_playlist_tracks(
        songs,
        play_stats,
        rules.model_dump(exclude_none=True),
    )
    return {
        "playlist_id": playlist.id,
        "name": playlist.name,
        "rules": rules.model_dump(exclude_none=True),
        "count": len(tracks),
        "tracks": tracks,
    }
