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
docker compose --env-file .env -f infrastructure/docker-compose.yml config --quiet
```

The preflight validates required settings, rejects placeholder/short JWT
secrets, requires a non-loopback PostgreSQL host, checks Supabase HTTPS
configuration and rejects wildcard/non-HTTPS production CORS origins. It never
prints secret values and makes no database or service changes.

## Email recovery delivery

Email-based recovery is optional and remains disabled until all server-side
SMTP settings and `PUBLIC_APP_URL` are configured:

- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`
- `SMTP_FROM_EMAIL`, plus exactly one secure transport:
  `SMTP_STARTTLS=true` (default, normally port 587), or
  `SMTP_STARTTLS=false` and `SMTP_USE_SSL=true` (implicit TLS, normally port 465).
- `PUBLIC_APP_URL` (HTTPS in production; localhost HTTP is permitted only for local development).

The preflight rejects partial SMTP configurations, insecure reset URLs and
ambiguous transport settings. Leave all SMTP sender/credential/app URL values
blank to keep email recovery disabled.

Never put SMTP credentials in frontend JavaScript or commit them. Before
enabling recovery, send a staging test email, verify that the link opens the
correct app origin, confirm expired and previously used links are rejected,
and confirm that a successful reset invalidates every active login session.
Use a sender/domain authorized by the chosen mail provider.

## Container deployment

The repository includes a three-service Compose deployment: PostgreSQL 16,
the non-root FastAPI API image, and a non-root Nginx frontend that proxies
`/api/` on the same origin. The host binds the frontend, API and database
listeners to loopback only. Place Caddy or another HTTPS reverse proxy in
front of `127.0.0.1:8080`; do not expose ports 5432, 8000 or 8080 publicly.

See `docs/CONTAINER_DEPLOYMENT.md` for the full Compose environment, host
proxy example, health checks and start sequence.

For the bundled PostgreSQL service, set `DATABASE_URL` to use hostname
`postgres` from inside the Compose network, for example
`postgresql+asyncpg://cloudtune:<url-safe-password>@postgres:5432/cloudtune`.
The password in that URL must match `POSTGRES_PASSWORD`. Do not use
`localhost` from inside the API container.
Set `DATABASE_SSL_MODE=disable` for the bundled Compose PostgreSQL service,
which does not enable TLS. The backend example defaults this setting to `auto`,
so override it in the root Compose `.env` before starting this stack. Use
`auto` or `require` with an external PostgreSQL service that supports TLS.

Run the preflight and Compose validation, then build the images. Back up the
database before applying schema changes. Apply migrations explicitly with
`docker compose --env-file .env -f infrastructure/docker-compose.yml run --rm api python -m app.db.init_db`
before starting the full stack. Normal API container startup does not mutate
the database or apply migrations automatically.

## Staging release sequence

1. Back up the current staging PostgreSQL database with
   `backend/scripts/backup_postgres.sh`.
2. Record the current Git commit and Alembic revision.
3. Deploy the candidate container/image to staging only.
4. Apply migrations with `python -m app.db.init_db` (the CI pipeline verifies
   the full revision chain through `0011_playlist_covers`).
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

## Health and maintenance operations

The API exposes two probes:

- `GET /api/healthz/live`: process liveness only. It remains independent of
  PostgreSQL and Supabase so an orchestrator does not restart a healthy process
  solely because a dependency is temporarily unavailable.
- `GET /api/healthz/ready`: runs `SELECT 1` against PostgreSQL and verifies
  that the required Supabase URL/key configuration is present. This confirms
  configuration, not end-to-end reachability of the Supabase Storage API.

Audit-event retention is dry-run-first. From `backend/`, inspect the count
before any cleanup:

```bash
python scripts/prune_security_events.py --days 365
```

Deletion requires the separate `--apply` flag and exact
`DELETE_OLD_SECURITY_EVENTS` confirmation value. The retention period is an
operator policy setting, not legal advice; align it with the applicable privacy
policy and retention obligations. No automatic destructive scheduler is
installed.

Orphaned Supabase object cleanup is also dry-run-first. After taking a verified
database backup, inspect eligible UUID-named, unreferenced objects:

```bash
python -m scripts.sweep_orphaned_storage --min-age-hours 48
```

Deletion requires both `--apply` and
`--confirm DELETE_ORPHAN_STORAGE_OBJECTS`. Unknown-age and non-CloudTune
objects are skipped. Validate the procedure against a staging bucket first;
do not run the destructive form against production as part of an untested
deployment.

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
