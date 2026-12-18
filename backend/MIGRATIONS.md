# Database migrations

CloudTune uses Alembic for schema changes. Do not rely on SQLAlchemy
`create_all()` to add columns to existing tables.

## Local setup

Run these commands from the `backend` directory with the project virtual
environment activated and `backend/.env` configured:

```powershell
alembic upgrade head
alembic current
```

The old `python -m app.db.init_db` command is retained as a compatibility
wrapper around `alembic upgrade head`.

## Existing databases

The first migration is an idempotent baseline: it creates missing tables and
indexes while leaving tables that already exist in place. It repairs a missing
`songs.uploaded_by` column by assigning legacy rows to the earliest existing
user account. If there are songs but no user account to own them, migration
stops rather than inventing an owner. Back up the database before migrations.

## Recent feature revisions

The current follow-on feature chain includes these ordered revisions:

- `0004_playback_state` — private current playback position and handoff owner.
- `0005_user_devices` — browser identities used specifically for playback sync.
- `0006_auth_sessions` — revocable server-side login sessions. Existing stateless
  JWT cookies do not contain a session ID, so browsers must sign in again once
  after this revision is deployed.
- `0007_smart_playlists` — saved dynamic Smart Crate rules.
- `0008_recommendation_feedback` — per-user likes/dislikes for New for You.
- `0009_security_events` — account-scoped security activity history.
- `0010_password_reset_tokens` — hashed, expiring, single-use email recovery tokens.
- `0011_playlist_covers` — optional playlist cover references to owned song artwork.

Apply the complete chain in order using `alembic upgrade head` (or the
compatibility wrapper `python -m app.db.init_db`). No migration in this list
uploads, deletes or rewrites music objects in Supabase Storage. Take a database
backup before applying migrations to a live database.

## Disposable PostgreSQL verification

The backend GitHub Actions workflow starts an isolated PostgreSQL service for
each run, applies `alembic upgrade head`, and verifies that the database is at
revision `0011_playlist_covers` with the required feature tables, indexes and foreign keys, including the playlist cover reference with `ON DELETE SET NULL`.
The database is ephemeral and contains no user music or production credentials.
Locally, the schema integration test runs only when
`CLOUDTUNE_TEST_DATABASE_URL` is explicitly set to a disposable database.

## PostgreSQL backup and restore rehearsal

Create a private, checksummed custom-format backup with
`bash scripts/backup_postgres.sh` from `backend/`. Configure
`SOURCE_DATABASE_URL` (or `DATABASE_URL`) and optionally `BACKUP_DIR`,
`BACKUP_RETENTION_DAYS`, and `PG_DUMP_DATABASE_URL`. The script verifies
the archive and writes a matching SHA-256 file.

To restore, pre-create a separate empty PostgreSQL database, then set
`BACKUP_FILE`, `SOURCE_DATABASE_URL`, `RESTORE_DATABASE_URL`, and
`RESTORE_CONFIRM=RESTORE_TO_DISPOSABLE_DATABASE` before running
`bash scripts/restore_postgres.sh`. The restore script checks the checksum,
refuses the source database and non-empty targets, restores the custom archive,
and verifies the Alembic head. Keep backups private, preferably encrypted at
rest, outside Git and outside the public web root. Rehearse restores in staging
before relying on a backup for recovery.

GitHub Actions performs this rehearsal against a second ephemeral database,
inserts a harmless marker row, restores the dump and confirms both the schema
revision and marker survived. This does not access a hosted or production DB.

## New schema changes

Create a revision instead of editing an applied revision:

```powershell
alembic revision --autogenerate -m "describe the schema change"
```

Review the generated file, especially foreign keys, defaults and data
backfills, then apply it with `alembic upgrade head`. Never put secret values
or user audio into migration files.
