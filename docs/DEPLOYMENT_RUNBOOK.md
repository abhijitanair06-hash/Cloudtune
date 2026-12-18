# CloudTune production deployment runbook

CloudTune should be deployed only after the following preflight, migration,
backup and browser checks pass in a staging environment. This guide does not
perform a deployment or alter a hosted database.

## Required configuration

Provide these variables through the deployment secret manager or a protected
server-side environment file:

- `DATABASE_URL`: PostgreSQL connection URL for the CloudTune database.
- `JWT_SECRET_KEY`: a newly generated random secret of at least 64 characters.
- `SUPABASE_URL`: the project's HTTPS Supabase URL.
- `SUPABASE_KEY`: server-side storage key; never place it in frontend code.
- `CORS_ORIGINS`: comma-separated exact frontend origins, each HTTPS in
  production. Do not use a wildcard.

Set `ENVIRONMENT=production`. Keep the Supabase `music` bucket private and
ensure the API generates short-lived signed URLs. Configure TLS at the reverse
proxy and do not expose PostgreSQL to the public Internet.

## Preflight

Run from the repository root on the intended deployment host after exporting
the variables:

```bash
bash backend/scripts/preflight.sh
docker compose -f infrastructure/docker-compose.yml config --quiet
```

The preflight validates required settings, rejects placeholder/short JWT
secrets, requires a non-loopback PostgreSQL host, checks Supabase HTTPS
configuration and rejects wildcard/non-HTTPS production CORS origins. It never
prints secret values and makes no database or service changes.

## Staging release sequence

1. Back up the current staging PostgreSQL database with
   `backend/scripts/backup_postgres.sh`.
2. Record the current Git commit and Alembic revision.
3. Deploy the candidate container/image to staging only.
4. Apply migrations with `python -m app.db.init_db` (the CI pipeline verifies
   the full revision chain through `0009_security_events`).
5. Run API smoke tests: health, login, song listing, stream URL generation,
   favorites/playlists, smart crates, recommendations, sessions, security
   activity and statistics.
6. Browser-test playback transitions, signed URLs, karaoke, upload, PWA
   installation, playback handoff and remote sign-out on Android and desktop.
7. Verify backup/restore using a separate empty staging database with
   `backend/scripts/restore_postgres.sh`. Do not test by overwriting the live
   source database.
8. Keep staging stable and observe logs before promoting the same image/config
   to production.

## Rollback principles

- Prefer rolling the application image back to the previous known-good commit
  while leaving additive schema revisions in place.
- Current Alembic downgrade functions are intentionally non-destructive;
  do not assume `alembic downgrade` will reverse a feature migration.
- If a schema rollback is genuinely required, restore a verified backup into a
  separate database first, validate it, plan a maintenance window, and only
  then decide how to switch the application connection.
- Never delete or overwrite the original database or backup during rehearsal.
- Preserve and securely store backups, checksums, logs and the deployed commit
  identifier for incident response.

## Release decision

Do not deploy until the following are true:

- Preflight and Compose configuration pass.
- Staging migration completes without errors.
- A fresh backup has a matching valid checksum.
- Restore rehearsal into a separate empty database succeeds.
- Authentication, storage signing, player, handoff, session revocation and
  mobile/browser checks pass.
- TLS, firewall rules, database network restrictions and secret management are
  reviewed.

Email-based account recovery and production monitoring/alert delivery remain
separate follow-up work.
