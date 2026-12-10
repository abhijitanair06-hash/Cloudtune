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
- [ ] Production deployment: VPS, Docker health checks, domain, Caddy and HTTPS
- [ ] Document and rehearse backup restoration and rollback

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
- [x] Rename playlists and reorder tracks (feature branch)
- [x] Include external Listener bookmarks as playlist metadata
- [ ] Playlist cover selection and custom artwork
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
- [ ] Email-based account recovery
- [x] Authenticated password change with current-password verification and other-session revocation
- [x] Playback-sync device inventory with editable browser names and forget controls
- [x] Server-backed authentication sessions with per-browser remote sign-out
- [x] Playback-state handoff foundation with a 45-second lease
- [ ] Validate handoff on real Android and desktop browsers
- [ ] WebSocket/push updates after polling-based sync is stable

## 6. Security and operations

- [x] Environment-only database and storage credentials
- [x] Owner-scoped library and playback APIs
- [x] Safe storage cleanup tooling and backup script foundation
- [ ] Verify restore into a clean staging database
- [x] Account-scoped security-event audit log for login, session, password, device and handoff events
- [ ] Monitoring, alerts and operational health checks
- [ ] VPS firewall, SSH hardening and deployment runbook

## Current integration sequence

1. Verify multi-device handoff, remote sign-out, recommendation feedback and yearly recap in real Android/desktop browsers.
2. Add a verified email-based account recovery flow; password changes now revoke other sessions.
3. Confirm database restore into staging and document audit-log retention/backup behavior.
4. Deploy only after migrations, HTTPS, backups and restore tests pass.
