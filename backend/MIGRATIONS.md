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

Apply the complete chain in order using `alembic upgrade head` (or the
compatibility wrapper `python -m app.db.init_db`). No migration in this list
uploads, deletes or rewrites music objects in Supabase Storage. Take a database
backup before applying migrations to a live database.

## Disposable PostgreSQL verification

The backend GitHub Actions workflow starts an isolated PostgreSQL service for
each run, applies `alembic upgrade head`, and verifies that the database is at
revision `0009_security_events` with the required feature tables and indexes.
The database is ephemeral and contains no user music or production credentials.
Locally, the schema integration test runs only when
`CLOUDTUNE_TEST_DATABASE_URL` is explicitly set to a disposable database.

## New schema changes

Create a revision instead of editing an applied revision:

```powershell
alembic revision --autogenerate -m "describe the schema change"
```

Review the generated file, especially foreign keys, defaults and data
backfills, then apply it with `alembic upgrade head`. Never put secret values
or user audio into migration files.
