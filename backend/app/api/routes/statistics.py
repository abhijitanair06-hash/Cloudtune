import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.jwt import get_current_user
from app.db.database import get_db
from app.models.recommendation import ListeningSession
from app.models.song import Song


router = APIRouter(prefix="/api/statistics", tags=["Listening Statistics"])


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _label(value: str | None) -> str:
    cleaned = " ".join((value or "").split())
    if not cleaned or cleaned.casefold() in {"unknown", "unknown artist", "n/a", "none", "null"}:
        return ""
    return cleaned


def build_listening_overview(
    rows: list[tuple[ListeningSession, Song]],
    days: int = 30,
    now: datetime | None = None,
) -> dict:
    """Build account-only listening metrics from its own play-session rows."""
    current = now or datetime.now(timezone.utc)
    today = current.date()
    window_start = today - timedelta(days=days - 1)

    track_stats: dict[int, dict] = {}
    artist_stats: dict[str, dict] = {}
    genre_stats: dict[str, dict] = {}
    daily = {
        (window_start + timedelta(days=index)).isoformat(): {"seconds": 0.0, "plays": 0}
        for index in range(days)
    }
    recent = []
    total_seconds = 0.0
    completed = 0
    skipped = 0
    artist_labels: dict[str, str] = {}
    genre_labels: dict[str, str] = {}

    ordered_rows = sorted(
        rows,
        key=lambda pair: _utc(getattr(pair[0], "started_at", None)) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )

    for session, song in ordered_rows:
        song_id = int(song.id)
        seconds = max(0.0, float(getattr(session, "listened_seconds", 0) or 0))
        started_at = _utc(getattr(session, "started_at", None))
        total_seconds += seconds
        completed += int(bool(getattr(session, "completed", False)))
        skipped += int(bool(getattr(session, "skipped", False)))

        track = track_stats.setdefault(
            song_id,
            {
                "id": song_id,
                "title": song.title,
                "artist": song.artist,
                "genre": song.genre,
                "plays": 0,
                "listened_seconds": 0.0,
                "last_played_at": None,
            },
        )
        track["plays"] += 1
        track["listened_seconds"] += seconds
        if started_at and (
            track["last_played_at"] is None or started_at > track["last_played_at"]
        ):
            track["last_played_at"] = started_at

        artist = _label(song.artist)
        if artist:
            key = artist.casefold()
            artist_labels.setdefault(key, artist)
            item = artist_stats.setdefault(key, {"plays": 0, "listened_seconds": 0.0})
            item["plays"] += 1
            item["listened_seconds"] += seconds

        genre = _label(song.genre)
        if genre:
            key = genre.casefold()
            genre_labels.setdefault(key, genre)
            item = genre_stats.setdefault(key, {"plays": 0, "listened_seconds": 0.0})
            item["plays"] += 1
            item["listened_seconds"] += seconds

        if started_at:
            day_key = started_at.date().isoformat()
            if day_key in daily:
                daily[day_key]["seconds"] += seconds
                daily[day_key]["plays"] += 1

        if len(recent) < 8:
            recent.append({
                "song_id": song_id,
                "title": song.title,
                "artist": song.artist,
                "started_at": started_at.isoformat() if started_at else None,
                "listened_seconds": round(seconds, 1),
                "completed": bool(getattr(session, "completed", False)),
            })

    total_plays = len(rows)
    listening_hours = (
        Decimal(str(total_seconds)) / Decimal("3600")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    top_tracks = sorted(
        track_stats.values(),
        key=lambda item: (item["plays"], item["listened_seconds"], item["title"] or ""),
        reverse=True,
    )[:8]
    for item in top_tracks:
        if item["last_played_at"] is not None:
            item["last_played_at"] = item["last_played_at"].isoformat()
        item["listened_seconds"] = round(item["listened_seconds"], 1)

    top_artists = sorted(
        (
            {
                "artist": artist_labels[key],
                "plays": value["plays"],
                "listened_seconds": round(value["listened_seconds"], 1),
            }
            for key, value in artist_stats.items()
        ),
        key=lambda item: (item["plays"], item["listened_seconds"], item["artist"].casefold()),
        reverse=True,
    )[:8]

    top_genres = sorted(
        (
            {
                "genre": genre_labels[key],
                "plays": value["plays"],
                "listened_seconds": round(value["listened_seconds"], 1),
            }
            for key, value in genre_stats.items()
        ),
        key=lambda item: (item["plays"], item["listened_seconds"], item["genre"].casefold()),
        reverse=True,
    )[:8]

    daily_series = [
        {
            "date": day,
            "seconds": round(value["seconds"], 1),
            "minutes": round(value["seconds"] / 60, 1),
            "plays": value["plays"],
        }
        for day, value in daily.items()
    ]

    return {
        "period_days": days,
        "summary": {
            "total_plays": total_plays,
            "listening_seconds": round(total_seconds, 1),
            "listening_hours": float(listening_hours),
            "unique_tracks": len(track_stats),
            "unique_artists": len(artist_stats),
            "unique_genres": len(genre_stats),
            "completed_plays": completed,
            "skipped_plays": skipped,
            "completion_rate": round(completed / total_plays, 3) if total_plays else 0.0,
            "skip_rate": round(skipped / total_plays, 3) if total_plays else 0.0,
        },
        "top_tracks": top_tracks,
        "top_artists": top_artists,
        "top_genres": top_genres,
        "daily": daily_series,
        "recent_plays": recent,
        "message": (
            "These stats use CloudTune play sessions recorded for this account. "
            "Listening before play-history tracking was enabled cannot be reconstructed."
        ),
    }


def build_yearly_recap(
    rows: list[tuple[ListeningSession, Song]],
    year: int,
) -> dict:
    """Summarize a calendar year from this user's recorded play sessions."""
    days_in_year = 366 if calendar.isleap(year) else 365
    recap_end = datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
    overview = build_listening_overview(rows, days=days_in_year, now=recap_end)

    monthly = {
        month: {"plays": 0, "listening_seconds": 0.0}
        for month in range(1, 13)
    }
    for session, _song in rows:
        started_at = _utc(getattr(session, "started_at", None))
        if started_at is None or started_at.year != year:
            continue
        values = monthly[started_at.month]
        values["plays"] += 1
        values["listening_seconds"] += max(
            0.0,
            float(getattr(session, "listened_seconds", 0) or 0),
        )

    monthly_series = [
        {
            "month": month,
            "label": calendar.month_abbr[month],
            "plays": values["plays"],
            "listening_seconds": round(values["listening_seconds"], 1),
            "listening_minutes": round(values["listening_seconds"] / 60, 1),
        }
        for month, values in monthly.items()
    ]
    busiest_month = max(
        monthly_series,
        key=lambda item: (item["listening_seconds"], item["plays"]),
        default=None,
    )
    if busiest_month is not None and busiest_month["plays"] == 0:
        busiest_month = None

    message = (
        f"Your {year} recap uses only CloudTune listening sessions recorded during that calendar year. "
        "Plays from before history tracking was enabled cannot be reconstructed."
    )
    if not rows:
        message = f"No tracked CloudTune listening sessions were found for {year}."

    return {
        "year": year,
        "summary": overview["summary"],
        "top_tracks": overview["top_tracks"],
        "top_artists": overview["top_artists"],
        "top_genres": overview["top_genres"],
        "monthly": monthly_series,
        "busiest_month": busiest_month,
        "recent_plays": overview["recent_plays"],
        "message": message,
    }


@router.get("/yearly")
async def get_yearly_recap(
    year: int | None = Query(default=None, ge=2000, le=2200),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    selected_year = year or datetime.now(timezone.utc).year
    user_id = int(current_user["user_id"])
    start = datetime(selected_year, 1, 1, tzinfo=timezone.utc)
    end = datetime(selected_year + 1, 1, 1, tzinfo=timezone.utc)
    result = await db.execute(
        select(ListeningSession, Song)
        .join(Song, Song.id == ListeningSession.song_id)
        .where(
            ListeningSession.user_id == user_id,
            Song.uploaded_by == user_id,
            ListeningSession.started_at >= start,
            ListeningSession.started_at < end,
        )
        .order_by(ListeningSession.started_at.desc())
    )
    rows = [(session, song) for session, song in result.all()]
    return build_yearly_recap(rows, selected_year)


@router.get("/overview")
async def get_listening_overview(
    days: int = Query(default=30, ge=7, le=180),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_id = int(current_user["user_id"])
    result = await db.execute(
        select(ListeningSession, Song)
        .join(Song, Song.id == ListeningSession.song_id)
        .where(
            ListeningSession.user_id == user_id,
            Song.uploaded_by == user_id,
        )
        .order_by(ListeningSession.started_at.desc())
    )
    rows = [(session, song) for session, song in result.all()]
    return build_listening_overview(rows, days=days)
