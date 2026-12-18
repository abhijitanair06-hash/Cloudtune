"""Safely find and optionally remove orphaned CloudTune Storage objects.

The default mode is a dry run. Deletion requires both --apply and the exact
confirmation token. Only canonical UUID-named audio/artwork objects older than
the selected grace period are considered; unrelated bucket objects are ignored.
"""

from __future__ import annotations

import argparse
import asyncio
import re
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from supabase import create_client

from app.core.config import settings
from app.db.database import AsyncSessionLocal, engine
from app.models.song import Song


_CONFIRMATION = "DELETE_ORPHAN_STORAGE_OBJECTS"
_MIN_AGE_HOURS = 24
_MAX_AGE_HOURS = 24 * 365
_OBJECT_NAME = re.compile(
    r"^(?P<identifier>[0-9a-f-]{36})\.(?:mp3|jpg|jpeg|png|webp)$",
    re.IGNORECASE,
)


def parse_timestamp(value: object) -> datetime | None:
    """Parse a Supabase timestamp and normalize it to UTC."""
    if not value:
        return None
    try:
        if isinstance(value, datetime):
            parsed = value
        else:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def is_cloudtune_managed_object(name: object) -> bool:
    """Accept only canonical UUID filenames used by CloudTune uploads."""
    if not isinstance(name, str):
        return False
    match = _OBJECT_NAME.fullmatch(name)
    if not match:
        return False
    try:
        return str(UUID(match.group("identifier"))) == match.group("identifier").lower()
    except (ValueError, AttributeError):
        return False


def find_orphaned_paths(
    objects: list[dict],
    referenced_paths: set[str],
    cutoff: datetime,
) -> tuple[list[str], int]:
    """Return old, unreferenced CloudTune objects and unknown-age count."""
    cutoff_utc = cutoff.astimezone(timezone.utc)
    orphan_paths: list[str] = []
    skipped_unknown_age = 0

    for item in objects:
        name = item.get("name") if isinstance(item, dict) else None
        if not is_cloudtune_managed_object(name) or name in referenced_paths:
            continue

        metadata = item.get("metadata") or {}
        created_at = parse_timestamp(
            item.get("created_at") or metadata.get("created_at")
        )
        if created_at is None:
            skipped_unknown_age += 1
            continue
        if created_at < cutoff_utc:
            orphan_paths.append(name)

    return orphan_paths, skipped_unknown_age


async def referenced_paths() -> set[str]:
    """Read every stored audio/artwork path before considering deletions."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Song.file_path, Song.cover_path))
        paths: set[str] = set()
        for file_path, cover_path in result.all():
            if file_path:
                paths.add(file_path)
            if cover_path:
                paths.add(cover_path)
        return paths


def list_bucket_objects(bucket):
    """List the bucket root using bounded pages."""
    offset = 0
    while True:
        page = bucket.list("", {"limit": 1000, "offset": offset})
        if not page:
            break
        for item in page:
            yield item
        offset += len(page)
        if len(page) < 1000:
            break


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Delete eligible orphan objects; without this, only report them.",
    )
    parser.add_argument(
        "--confirm",
        default=None,
        help=f"Required with --apply: {_CONFIRMATION}",
    )
    parser.add_argument(
        "--min-age-hours",
        type=int,
        default=48,
        help="Grace period (24–8760 hours; default: 48).",
    )
    args = parser.parse_args()

    if not _MIN_AGE_HOURS <= args.min_age_hours <= _MAX_AGE_HOURS:
        parser.error(
            f"--min-age-hours must be between {_MIN_AGE_HOURS} and {_MAX_AGE_HOURS}"
        )
    if args.apply and args.confirm != _CONFIRMATION:
        parser.error(f"--apply requires --confirm {_CONFIRMATION}")
    if not args.apply and args.confirm:
        parser.error("--confirm is only valid together with --apply")

    client = create_client(settings.supabase_url, settings.supabase_key)
    bucket = client.storage.from_(settings.supabase_bucket)

    try:
        referenced = await referenced_paths()
        cutoff = datetime.now(timezone.utc) - timedelta(hours=args.min_age_hours)
        objects = await asyncio.to_thread(lambda: list(list_bucket_objects(bucket)))
        orphan_paths, skipped_unknown_age = find_orphaned_paths(
            objects, referenced, cutoff
        )

        print(f"Referenced song/artwork objects: {len(referenced)}")
        print(
            f"Eligible orphan objects (older than {args.min_age_hours}h): "
            f"{len(orphan_paths)}"
        )
        print(
            "Objects skipped because age could not be verified: "
            f"{skipped_unknown_age}"
        )
        for path in orphan_paths:
            print(f"{'DELETE' if args.apply else 'DRY-RUN'} {path}")

        if not args.apply:
            print("Dry run only. No objects were removed.")
            return

        removed = 0
        for offset in range(0, len(orphan_paths), 100):
            batch = orphan_paths[offset : offset + 100]
            response = await asyncio.to_thread(bucket.remove, batch)
            error = getattr(response, "error", None)
            if error:
                raise RuntimeError(f"Supabase Storage rejected a delete batch: {error}")
            removed += len(batch)
        print(f"Removed {removed} orphan object(s).")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
