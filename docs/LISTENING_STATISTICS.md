# CloudTune listening statistics

The Home **Listening Stats** panel summarizes the signed-in account's own
recorded playback sessions.

## Metrics

- Total play sessions, cumulative listening hours, unique tracks, artists and
  genres.
- Completion and skip totals/rates.
- Top tracks and artists by tracked plays/listening time.
- A selectable 7-, 30- or 90-day daily listening trend.
- The most recent eight recorded play sessions.

## API

`GET /api/statistics/overview?days=30` returns the account's summary, daily
series, top artists, top tracks, top genres and recent plays. The `days`
parameter accepts 7 through 180.

The endpoint filters listening sessions by the authenticated user and joins
only songs owned by that same user. It does not expose global or other users'
history.

## Data coverage

CloudTune records a new listening session when a user starts a track. Progress
updates accumulate played seconds while ignoring large seeking jumps. A play
that started before listening-history tracking was enabled cannot be
reconstructed; the dashboard states this limitation rather than estimating
old listening time.
