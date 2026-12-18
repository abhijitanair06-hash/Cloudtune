#!/usr/bin/env python3
"""Dry-run-first cleanup for old CloudTune security audit events.

Run from backend/ with the CloudTune environment configured:
  python scripts/prune_security_events.py --days 365
  python scripts/prune_security_events.py --days 365 --apply --confirm DELETE_OLD_SECURITY_EVENTS
Only security_events are affected. Auth sessions, users, library rows and
Supabase Storage objects are never touched.
"""
import argparse
import asyncio
from pathlib import Path
import sys

# Allow direct invocation as `python scripts/prune_security_events.py` from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, func, select

from app.core.security_retention import (
    DEFAULT_SECURITY_EVENT_RETENTION_DAYS,
    MAX_SECURITY_EVENT_RETENTION_DAYS,
    MIN_SECURITY_EVENT_RETENTION_DAYS,
    security_event_retention_cutoff,
)
from app.db.database import AsyncSessionLocal
from app.models.security_event import SecurityEvent


CONFIRMATION = "DELETE_OLD_SECURITY_EVENTS"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prune old CloudTune security events safely.")
    parser.add_argument(
        "--days",
        type=int,
        default=DEFAULT_SECURITY_EVENT_RETENTION_DAYS,
        help=(
            f"Retain at least this many days "
            f"({MIN_SECURITY_EVENT_RETENTION_DAYS}-{MAX_SECURITY_EVENT_RETENTION_DAYS})."
        ),
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually delete matching rows. Default behavior is dry-run only.",
    )
    parser.add_argument(
        "--confirm",
        default="",
        help=f"Required exact confirmation value when --apply is used: {CONFIRMATION}",
    )
    args = parser.parse_args()
    # Validate before opening a database connection.
    security_event_retention_cutoff(args.days)
    if args.apply and args.confirm != CONFIRMATION:
        parser.error(f"--apply requires --confirm {CONFIRMATION}")
    if not args.apply and args.confirm:
        parser.error("--confirm is only valid together with --apply")
    return args


async def run(retention_days: int, apply: bool) -> int:
    cutoff = security_event_retention_cutoff(retention_days)
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(func.count(SecurityEvent.id)).where(
                SecurityEvent.created_at < cutoff
            )
        )
        matching = int(result.scalar_one() or 0)

        if not apply:
            print(
                f"DRY RUN: {matching} security event(s) older than "
                f"{retention_days} days would be deleted."
            )
            return matching

        deleted = await db.execute(
            delete(SecurityEvent).where(SecurityEvent.created_at < cutoff)
        )
        await db.commit()
        deleted_count = int(deleted.rowcount or 0)
        print(
            f"APPLIED: deleted {deleted_count} security event(s) older than "
            f"{retention_days} days."
        )
        return deleted_count


def main() -> None:
    args = parse_args()
    asyncio.run(run(args.days, args.apply))


if __name__ == "__main__":
    main()
