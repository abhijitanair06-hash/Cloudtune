# CloudTune Smart Crates

Smart Crates are saved playlist rules rather than fixed lists of song IDs. The
track list is recalculated each time a crate is opened, using the signed-in
user's own active library and recorded listening history.

## Available rules

- Genre contains and artist contains (case-insensitive text filters).
- Inclusive release-year bounds.
- Minimum recorded play count.
- Played within a selected number of days.
- Only unplayed tracks.
- Sorting by recently added, title, year, most played, listening time or
  recently played.
- A maximum result size between 1 and 500 tracks.

The unplayed rule cannot be combined with minimum-play or recent-play filters.
“Unplayed” means no recorded CloudTune listening session; plays from before
history tracking was enabled cannot be reconstructed, so early smart crates
may include familiar songs.

## API

All endpoints require an active CloudTune login session:

- `GET /api/library/smart-playlists`
- `POST /api/library/smart-playlists`
- `PATCH /api/library/smart-playlists/{playlist_id}`
- `DELETE /api/library/smart-playlists/{playlist_id}`
- `GET /api/library/smart-playlists/{playlist_id}/tracks`

The track endpoint evaluates the saved rules against the current user's
non-deleted catalogue. It does not duplicate, move or delete music files and
does not create frozen playlist-track rows.

Saved crate names are unique per account, case-insensitively. The rules and
crate itself are private to the owner.
