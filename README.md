# Football Match Intelligence

A research-first, pre-match football statistics forecasting bot. Current scope is **the English Premier League only**, starting with total corners.

## What it does today

- Downloads the 2026/27 Premier League results and fixture CSVs from [open-matchday](https://github.com/oladeeayo/open-matchday).
- Generates a short-horizon report for fixtures in the next seven days.
- Uses completed matches with valid corner counts; missing values are never treated as zero.
- Predicts home, away and total corners using venue-split team attack/defence rates.
- Shrinks small team samples towards league averages and gives more weight to recent matches.
- Estimates negative-binomial overdispersion from the training window only; near-Poisson data is not forced into an arbitrary high-dispersion setting.
- Runs chronological walk-forward evaluation; all matches on a date are forecast from strictly earlier dates.
- Benchmarks team forecasts against a league-average baseline.
- Reports MAE, RMSE, Brier score and log loss separately from betting profitability.

## Data and limitations

The current source is a free, daily-refreshed compilation of public feeds. Its README describes a merge of fixture/result providers and FotMob corner statistics. It is not an official Premier League feed, does not update live, and has no bookmaker odds, lineups, injuries, xG or possession/passing data. The source uses a fixed CET-1 kickoff-time convention; verify kickoff times against the official Premier League schedule. The source field identifies the provider of the match row; corner statistics may have a separate upstream provider.

The source is offered for informational, non-commercial use with attribution. Review its current terms before redistribution or any commercial use. Do not commit proprietary provider data.

### Odds status

The current feed does not include bookmaker prices. In particular, no permanently free, stable corner-market odds feed has been verified for this project. Some providers expose corners odds only through trials or paid plans; others offer free credits but do not include corner markets. The bot therefore does not invent prices or issue a value-bet recommendation when a real price is unavailable. A future odds adapter must store bookmaker, market, line, decimal price and capture timestamp.

## Setup

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -e ".[dev]"
pytest
```

## Local commands

Create a CSV with one row per completed match and columns:

```csv
date,home_team,away_team,home_corners,away_corners
2024-08-16,Manchester United,Fulham,4,8
```

Evaluate with a time-ordered expanding window:

```bash
football-intelligence evaluate data/matches.csv --min-history 30 --line 9.5 --output evaluation.csv
```

Forecast a future fixture:

```bash
football-intelligence predict data/matches.csv --home "Arsenal" --away "Chelsea" --date 2025-01-01
```

## Model safeguards

- The current model is a recency-weighted, venue-split team-rate baseline with shrinkage and a fitted negative-binomial dispersion parameter.
- Fitted parameters use only the training window. No same-day result leakage is allowed.
- A displayed probability is a model estimate, not a guarantee or a validated betting edge.
- The same-season walk-forward report is diagnostic only; independent season validation and forward paper tracking are required.
- A market price is not a value bet unless the model is calibrated and the offered price exceeds a conservative fair-price threshold after uncertainty and bookmaker margin are considered.
- No automated betting or bookmaker account actions.

## Roadmap

1. Validate and monitor the source feed, team names, fixture completeness and statistic coverage.
2. Compare the current corner model with league-average and Poisson baselines using walk-forward tests.
3. Add probability calibration and uncertainty intervals only after enough out-of-sample data exists.
4. Add team shots and shots on target using their own count models and coverage checks.
5. Add possession and passes only when a lawful, timestamped pre-match source is available.
6. Integrate real bookmaker odds only through a stable, permitted feed; never fabricate missing prices.
7. Track odds snapshots, de-vig probabilities, closing-line value and paper-trading performance separately from forecast accuracy.
