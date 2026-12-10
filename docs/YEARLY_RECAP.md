# CloudTune yearly listening recap

The yearly recap summarizes one calendar year of play sessions recorded by
CloudTune for the signed-in account.

## API

`GET /api/statistics/yearly?year=2026` returns:

- Total tracked listening time, plays, unique tracks/artists/genres, completions
  and skips.
- Top tracks, top artists and top genres for that year.
- Monthly listening-time and play-count totals.
- The busiest month and recent plays from the selected year.

The year can be any value from 2000 through 2200; if omitted, CloudTune uses
the current UTC calendar year.

## Coverage

The recap is based only on recorded play sessions in the chosen year. CloudTune
cannot reconstruct listening from before play-history recording was enabled.
A current-year recap is year-to-date, not a forecast. Empty years show zero
recorded activity rather than estimated totals.

The endpoint joins each session to songs owned by the authenticated user and
does not use another account's history.
