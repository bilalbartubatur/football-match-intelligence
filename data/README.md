# Data

Put your licensed historical match CSV here as `matches.csv`.

Required columns:
`date,home_team,away_team,home_corners,away_corners`

- `date` must be the fixture date (YYYY-MM-DD).
- One row per match.
- Corners must be non-negative integers.
- Do not add post-kickoff features to a pre-match dataset.
- Do not commit proprietary or unlicensed provider data to this public repository.
