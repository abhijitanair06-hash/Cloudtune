# CloudTune Smart Playlists

Smart Playlists (shown as **Smart Crates**) save rules, not a frozen list of
song IDs. Each time a crate is opened, CloudTune evaluates its rules against
the signed-in user's current non-deleted library and listening history.

## Available rules

- **Genre contains** — case-insensitive substring match on the song genre.
- **Artist contains** — case-insensitive substring match on the artist.
- **Year from / to** — inclusive release-year bounds.
- **Minimum plays** — include tracks with at least the selected play count.
- **Played within** — include tracks whose most recent recorded play falls
  inside the selected number of days.
- **Only unplayed** — include tracks with no recorded play session.
- **Sort by** — recently added, title, release year, most played, listening
  time or recently played.
- **Max tracks** — between 1 and 500; the UI offers common limits.

The unplayed rule cannot be combined with minimum-play or recently-played
filters because those requirements conflict.

## API

All routes require a CloudTune login session:

- `GET /api/library/smart-playlists`
- `POST /api/library/smart-playlists`
- `PATCH /api/library/smart-playlists/{playlist_id}`
- `DELETE /api/library/smart-playlists/{playlist_id}`
- `GET /api/library/smart-playlists/{playlist_id}/tracks`

The track endpoint recalculates current matches; it does not duplicate or
move audio objects and does not create static playlist-track rows.

## Privacy and scope

Saved rules are owned by one user. Catalogue and listening-history queries
are always scoped to that account; track counts and play counts from other
CloudTune users are not used to populate a personal smart crate.
