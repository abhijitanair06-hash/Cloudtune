# CloudTune roadmap

This roadmap reflects the vanilla-JavaScript + FastAPI product that exists in
this repository. It replaces the old aspirational Next.js checklist.

## 1. Core platform

- [x] FastAPI app, configuration, logging, health and error handling
- [x] PostgreSQL + async SQLAlchemy
- [x] Alembic schema migrations
- [x] Private Supabase audio and cover storage
- [x] Authenticated song upload, streaming, metadata and owner-scoped library
- [x] Upload validation, per-user SHA-256 duplicate detection and storage meter
- [x] Trash, restore and permanent-delete workflows
- [x] Production configuration preflight and staging-first deployment/rollback runbook
- [x] PostgreSQL custom-format backup, checksum validation and disposable-database restore verification in CI
- [x] Opt-in Compose backup job with a daily persistent systemd timer template
- [ ] Verify encrypted off-host backup copies and a scheduled restore rehearsal in staging
- [ ] Rehearse restore and application rollback in a real staging environment
- [ ] Production deployment: VPS, Docker health checks, domain, Caddy and HTTPS

## 2. Player experience

- [x] Play, pause, previous, next and seek
- [x] Volume, playback speed and sleep timer
- [x] Queue, play-next, shuffle and repeat
- [x] Preloaded two-deck transitions with crossfade fallback
- [x] Visualizer, keyboard shortcuts and Media Session integration
- [x] Playback position restore in the same browser
- [ ] Browser/device compatibility test matrix for long tracks, seek and crossfade
- [ ] Optional transcoding strategy after measuring actual device/codec problems

## 3. Library and playlists

- [x] Search by title, artist, album and genre
- [x] Cloud-synced Favorites
- [x] Create and delete playlists
- [x] Add and remove tracks
- [x] Rename playlists and reorder tracks
- [x] Include external Listener bookmarks as playlist metadata
- [x] Custom playlist covers referencing artwork already in the user's library
- [x] Smart playlists with dynamic genre, artist, year, play-count, unplayed and recent-play rules

## 4. Discovery

- [x] Moment Search with browser-side audio-feature indexing
- [x] Thought Search / Mind Mix from natural-language descriptions and indexed sound features
- [x] New for You based on listening behavior and library signals
- [x] Listener for short-clip identification and remembered-lyric search
- [x] Karaoke / timed lyric highlighting
- [x] Recommendation feedback controls with per-account likes/dislikes and undo
- [x] Listening statistics with personal totals, recent plays, rankings and daily trends
- [x] Calendar-year listening recap from recorded play history

## 5. Accounts and device continuity

- [x] Single-account registration bootstrap and login/logout
- [x] HttpOnly cookie-based browser session
- [x] Login rate limiting and request-origin checks for cookie-authenticated changes
- [x] Hashed, expiring, single-use email password recovery flow (SMTP configuration required to send mail)
- [ ] Configure SMTP and verify real recovery email delivery in staging
- [x] Authenticated password change with current-password verification and other-session revocation
- [x] Playback-sync device inventory with editable browser names and forget controls
- [x] Server-backed authentication sessions with per-browser remote sign-out
- [x] Playback-state handoff foundation with a 45-second lease
- [ ] Validate handoff and remote sign-out on real Android and desktop browsers with live Supabase
- [ ] WebSocket/push updates after polling-based sync is stable

## 6. Security and operations

- [x] Environment-only database and storage credentials
- [x] Owner-scoped library and playback APIs
- [x] Dry-run-first orphaned Supabase Storage cleanup with UUID allowlist and explicit deletion confirmation
- [x] PostgreSQL backup/restore scripts with CI restore to a separate disposable database
- [x] Separate liveness and readiness probes (database query + storage configuration check)
- [x] Request correlation across Nginx and FastAPI with sanitized access timing logs
- [x] Production preflight script and deployment/rollback runbook
- [x] Account-scoped security-event audit log for login, session, password, device and handoff events
- [x] Dry-run-first audit-event retention tooling; no automatic destructive schedule
- [ ] Verify restore and rollback in a clean staging environment
- [x] Dependency-free external synthetic monitor for liveness/readiness and latency; exits non-zero for alert integrations
- [x] Hardened one-minute systemd timer template for an independent observer host
- [ ] Configure external alert delivery and on-call procedures
- [ ] VPS firewall, SSH hardening, domain and HTTPS configuration

## Current integration sequence

1. Run real Android/desktop browser checks for playback transitions, handoff, remote sign-out, PWA installation and signed Supabase streams.
2. Rehearse PostgreSQL restore and application rollback against a clean staging environment; validate orphan cleanup against a non-production bucket before any deletion.
3. Configure SMTP and verify email delivery for the implemented recovery flow.
4. Configure monitoring/alerts, HTTPS, firewall and SSH hardening, then deploy only after staging acceptance.
