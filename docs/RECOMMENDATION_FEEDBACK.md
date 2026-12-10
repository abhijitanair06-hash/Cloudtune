# Personal recommendation feedback

New for You supports two explicit signals on each recommended track:

- **More like this** records a positive vote. It adds weight to that track's
  artist and genre for this account.
- **Not for me** records a negative vote. The exact track is removed from the
  feed, and candidates sharing the disliked artist/genre receive a modest
  ranking penalty.

A feedback vote is stored per user and song. A later vote replaces the earlier
vote. The Library/Home feedback history lists recent votes and lets the user
undo one; undoing removes the vote and allows that song to re-enter the feed.

## API

All routes require an active CloudTune login session:

- `PUT /api/recommendations/feedback/{song_id}` with
  `{"sentiment":"like"}` or `{"sentiment":"dislike"}`.
- `GET /api/recommendations/feedback?limit=20` — list this account's latest
  votes.
- `DELETE /api/recommendations/feedback/{song_id}` — remove this account's
  vote for the song.

The API checks that the song belongs to the current user and is not in Trash.
The database enforces one current vote per user/song pair. Feedback is never
shared across accounts and does not use a paid AI service.

The ranking remains a transparent heuristic: listening history, Favorites,
artist/genre metadata and explicit recommendation feedback are combined; a
negative vote is a preference hint, not a permanent block on an entire artist
or genre.
