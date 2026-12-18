# CloudTune 🎵

CloudTune is a personal, private cloud music library designed for listening
across an Android phone and a laptop. Its visual direction is warm cream,
signal orange and strong black outlines: a record-crate interface rather than
a generic streaming-service clone.

## Architecture

The repository's implemented stack is:

- **Frontend:** semantic HTML, custom CSS and vanilla JavaScript in `frontend/`
- **Backend:** FastAPI with asynchronous SQLAlchemy in `backend/app/`
- **Database:** PostgreSQL
- **Schema changes:** Alembic migrations
- **Audio and artwork:** private Supabase Storage bucket with short-lived signed URLs
- **Installability:** Progressive Web App shell with a service worker

The older Next.js/React/Tailwind description was a proposal, not the current
implementation. Do not introduce a second frontend stack without an explicit
architecture decision.

## Implemented product areas

### Personal music library
- Upload MP3s and optional cover art.
- Read and edit track metadata.
- Search by title, artist, album and genre.
- Check storage usage and upload limits.
- Detect duplicate uploads using per-user SHA-256 hashes.
- Move tracks to Trash, restore them, or permanently delete them.

### Player
- Play, pause, seek, previous and next.
- Queue, play-next, shuffle, repeat and playback-state persistence.
- Preload the next stream and crossfade when the browser has buffered both tracks.
- Playback speed, volume, sleep timer and audio visualizer.
- Keyboard shortcuts and browser Media Session controls where supported.
- Resume the last track and position in the same browser.

Crossfade is a best-effort transition, not a guarantee of sample-accurate gapless
playback. Browser support, network conditions and stream readiness affect the
result.

### Library organization and discovery
- Cloud-synced Favorites.
- Cloud-synced playlists with create, rename, delete, add, remove and reorder.
- Custom playlist covers reuse artwork from the user's own library with short-lived signed URLs; they do not duplicate audio or image files.
- Listener bookmarks can be included in playlists without copying external
  audio into CloudTune.
- **Moment Search** indexes compact sound-feature summaries in the browser and
  finds similar moments in the user's indexed library.
- **Thought Search / Mind Mix** ranks the user's own tracks from a text
  description, metadata and available audio profiles. It cannot literally
  read thoughts.
- **New for You** uses listening duration, replays, completions, skips,
  favorites and catalogue signals to rank unheard tracks.

### Listener and karaoke
- Listener can identify a short user-recorded sample through ShazamIO or search
  for a remembered lyric line. Third-party recognition and public lyrics
  services can change or throttle their free access.
- Karaoke can retrieve timed lyrics when available and highlight the current
  line while playback advances.
- External Listener results are metadata bookmarks; they are not downloadable
  audio or playable CloudTune files unless the user separately uploads music
  they own or have permission to store.

### Authentication and privacy
- The app uses an HttpOnly session cookie rather than exposing the login token
  to frontend JavaScript.
- Cookie-authenticated changes check request origin; cookies use SameSite
  strict and are marked Secure outside local development.
- Login has rate limiting and registration closes after the first personal
  account has been created.
- Song and library queries are scoped to the authenticated owner.
- Signed audio URLs and private storage credentials must never be stored in
  frontend source, Git history, or playback-sync records.

### Accounts, security and device continuity
- Server-backed authentication sessions support listing active sessions,
  revoking one session, signing out other sessions and rotating the current
  session after a password change.
- Password change verifies the current password, enforces password policy and
  revokes other sessions. Email recovery uses SHA-256-hashed, single-use,
  30-minute tokens; successful recovery revokes all active login sessions.
- The account security activity page records security-relevant events without
  storing passwords, bearer tokens or raw IP addresses in event metadata.
- A registered-device inventory supports naming and forgetting playback-sync
  devices. Forgetting a playback-sync device is distinct from revoking its
  authentication session.
- Cross-device handoff uses a short-lived per-account playback lease and a
  **Continue here** prompt. The receiving device obtains its own fresh signed
  stream URL after the user confirms the handoff. This is merged into `main`,
  but still needs real Android/desktop browser testing against the live
  Supabase project.

### Email account recovery
- Password-reset requests use the same response for known and unknown email
  addresses. Requests and confirmations are rate-limited.
- Raw tokens are sent only in email links; only SHA-256 token hashes are stored.
  Links expire after 30 minutes and become invalid after use or a newer request.
- Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`,
  `SMTP_FROM_EMAIL`, `SMTP_STARTTLS` or `SMTP_USE_SSL`, and
  `PUBLIC_APP_URL` in the protected backend environment to enable delivery.
- The reset token is carried in the URL fragment, removed from the address bar
  after the app reads it, and held in memory only.

### Statistics and personal recommendations
- Account-scoped listening statistics include listening time, completed/skipped
  plays, daily trends, recent activity and top tracks/artists/genres.
- Smart Crates are dynamic playlists backed by saved rules.
- Recommendation feedback stores per-account likes/dislikes and supports undo.
- The yearly recap is generated from recorded listening history; it does not
  reconstruct history from before tracking was enabled.

### Operations and recovery
- `/api/healthz/live` reports process liveness without depending on external
  services. `/api/healthz/ready` checks PostgreSQL with `SELECT 1` and verifies
  that Supabase configuration is present; it does not prove that the Storage
  API is reachable.
- `backend/scripts/preflight.sh` checks production configuration before a
  deployment. `backend/scripts/cloudtune_monitor.py` probes public liveness and
  readiness endpoints without credentials and emits machine-readable results
  for external alert integrations. A hardened systemd timer template supports
  a one-minute observer schedule. `docs/MONITORING.md` documents usage.
  `docs/DEPLOYMENT_RUNBOOK.md` documents staging-first release and rollback.
- PostgreSQL backup and restore scripts use custom-format dumps, checksums and
  a separately confirmed restore target. GitHub Actions has verified restore
  into a second disposable PostgreSQL database. An opt-in Compose backup job and
  daily systemd timer template are available for self-hosted deployments; see
  `docs/DATABASE_BACKUP_RESTORE.md`.
- `backend/scripts/prune_security_events.py` is dry-run by default; event
  deletion requires an explicit confirmation token.
- `backend/scripts/sweep_orphaned_storage.py` lists only old, unreferenced,
  UUID-named CloudTune audio/artwork objects. It is dry-run by default and
  requires an explicit confirmation token before deletion.

These operational safeguards are implemented and CI-tested, but encrypted
off-host backup replication, a clean staging restore, live Supabase recovery
rehearsal, HTTPS/VPS hardening and production deployment have not been performed.

The PWA caches the static application shell only. It intentionally does not
cache private API responses, signed stream URLs or music files for offline use.

## Local development

These instructions are for when a development machine is available again.
They do not need to be run to review the source code.

1. Use Python 3.12 and create a virtual environment inside `backend/`.
2. Install `backend/requirements.txt`.
3. Copy `backend/.env.example` to `backend/.env`.
4. Set a unique random `JWT_SECRET_KEY` (at least 64 characters), the
   `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_KEY`, and the bucket name.
5. Set `CORS_ORIGINS` to the exact local frontend origins.
6. From `backend/`, run `python -m app.db.init_db` to apply Alembic migrations.
7. Start FastAPI with `uvicorn app.main:app --reload`.
8. Serve `frontend/` with a local static server such as VS Code Live Server.

GitHub Actions runs the complete Alembic chain against a temporary PostgreSQL
service and verifies a backup/restore into a second disposable database. Local
integration tests require an explicitly disposable `CLOUDTUNE_TEST_DATABASE_URL`.

## PostgreSQL backup and restore

- Create a private custom-format database dump with
  `bash backend/scripts/backup_postgres.sh`.
- Backups include a SHA-256 checksum and use a configurable retention period.
- Restore into a pre-created empty, separate database with
  `bash backend/scripts/restore_postgres.sh` only after checking the target
  and setting `RESTORE_CONFIRM=RESTORE_TO_DISPOSABLE_DATABASE`.
- Both scripts use environment-provided connection URLs. Backup output is
  excluded from Git; protect retained backup files and preferably encrypt them
  at rest. Rehearse restoration into staging before relying on disaster recovery.

See `docs/DATABASE_BACKUP_RESTORE.md` for full details.
 
## Development principles

- Preserve the cream / orange / black-outline design system.
- Keep music files in private object storage; the database stores metadata and
  object paths, not the audio bytes.
- Scope every library mutation by the authenticated user.
- Treat migrations as additive and back up a database before applying them to
  a real environment.
- Do not add paid AI APIs or expose service-role credentials to the browser
  without an explicit product and security decision.
- Keep unfinished work on feature branches and use CI before integration.
