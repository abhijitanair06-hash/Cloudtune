# CloudTune playlists

Cloud playlists are owned by the signed-in CloudTune account. Playlist names and
track order are stored in PostgreSQL; the browser does not treat localStorage
as the source of truth after the one-time migration of older local playlists.

## Supported actions

- Create a playlist with a unique name (case-insensitive per account).
- Rename a playlist without changing its tracks.
- Delete a playlist without deleting the music files.
- Add or remove songs from the authenticated user's own library.
- Move a track up or down. CloudTune persists the full ordered list and renders
  the exact order returned by the API.
- Choose or clear custom playlist artwork using a cover image from a song in
  the same account's library. CloudTune stores only the song reference and does
  not duplicate the image.
- Keep Listener discoveries as separate playlist entries. These are external
  metadata/bookmarks and do not become copied or downloaded audio files.

## API

Every route below requires the CloudTune authenticated session:

- `GET /api/library/playlists`
- `POST /api/library/playlists` with `{"name":"Late Night Drive"}`
- `PATCH /api/library/playlists/{playlist_id}` with `{"name":"Night Drives"}`
- `DELETE /api/library/playlists/{playlist_id}`
- `PUT /api/library/playlists/{playlist_id}/tracks/{song_id}` to add
- `DELETE /api/library/playlists/{playlist_id}/tracks/{song_id}` to remove
- `PUT /api/library/playlists/{playlist_id}/tracks/order` with
  `{"song_ids":[18,12,21]}` to replace the order
- `PUT /api/library/playlists/{playlist_id}/cover` with
  `{"cover_song_id":18}` to select artwork, or `{"cover_song_id":null}` to clear it

The reorder endpoint requires an exact permutation of the playlist's current
song IDs. It rejects duplicates, missing tracks, extra tracks and stale orders
with HTTP 409 rather than silently dropping or inventing entries. Positions
are rewritten as zero-based contiguous integers.

The cover endpoint accepts only an active song owned by the same account and
requires that song to have cover artwork. Playlist payloads include a short-lived
signed `cover_url`; the private Storage object path is never exposed.

Playlist changes affect metadata only. They never move, duplicate or delete the
stored audio objects.

## UI

In the Playlists view, open a mix to see its tracks. Use **RENAME** to change
the name, and the up/down controls on each row to change its order. The first
track cannot move up and the last track cannot move down. These controls are
buttons with accessible labels, not drag-only targets, so they remain usable
on touch screens and with a keyboard.
