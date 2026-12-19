# Football Match Intelligence

A research-first, pre-match football statistics bot. Current competition scope is **the English Premier League only**.

## Current capabilities

- Daily report for upcoming Premier League fixtures, filtered to matches that have not kicked off yet.
- Immutable first-seen forecast ledger in `reports/paper_predictions.csv`; settled automatically when results arrive, enabling genuine forward paper testing.
- Home/away team forecasts for total corners, total shots and shots on target.
- Venue-split team attack/defence rates, recency weighting and shrinkage towards league averages.
- Negative-binomial count distributions with dispersion estimated from each training window.
- Chronological walk-forward evaluation; all fixtures on a date are predicted from strictly earlier dates.
- Baseline comparison against league-average forecasts using MAE, RMSE, Brier score and log loss.
- Optional real pre-match total-corners odds from UK Odds API, with bookmaker, line, timestamp and de-vig probability.
- Input validation for dates, team names, duplicate fixtures, non-finite values and impossible count observations.
- No automated bet placement.

## Data sources

### Match statistics

The report uses [open-matchday](https://github.com/oladeeayo/open-matchday), a free daily-updated 2026/27 CSV compilation. Its Premier League results file includes match scores, shots, shots on target and corners. Blank values are missing observations, not zeroes. The dataset is not live and is offered for informational, non-commercial use with attribution; upstream provider terms also apply.

The source does not currently provide possession, passes, lineups, injuries, player-level shot counts or xG for this Premier League feed. Those are not fabricated or inferred in the report. The source's kickoff times use a fixed UTC+1 convention; the bot converts these to UK and Türkiye local time and filters out matches whose kickoff has passed. Always verify late fixture changes against the [official Premier League fixture list](https://www.premierleague.com/en/news/4675097).

### Bookmaker odds (optional)

The odds adapter supports [UK Odds API](https://docs.ukoddsapi.com/). Its Free plan currently advertises 300 requests/month, two fixed UK bookmakers (10Bet and BetFred), and core markets including total corners. The API requires an account and an API key; this is not a keyless feed. The bot only queries corner prices for fixtures within 48 hours of kickoff to limit quota usage.

To enable it:

1. Create a Free account at [UK Odds API](https://ukoddsapi.com/sign-up) and copy the API key.
2. In this GitHub repository, open **Settings → Secrets and variables → Actions → New repository secret**.
3. Set the secret name to `UKODDS_API_KEY` and paste the key as its value.

Never put the key in source code, a CSV, or a public commit. Without this secret, the bot still generates statistical reports and clearly states that bookmaker prices were not retrieved. The free tier covers only the two named UK bookmakers; it does not promise Turkish bookmaker prices. Check the provider's current terms before redistributing odds data.

## Model safeguards

- The current models are transparent statistical baselines, not proven betting systems.
- Each statistic is trained only on rows where that statistic is actually available.
- Same-day results are excluded from same-day predictions.
- Invalid or impossible observations are discarded or cause the run to fail; they are never silently converted to zero.
- Model forecasts are compared with a league-average baseline. A model that loses to the baseline is explicitly labelled as such.
- Same-season walk-forward tests are diagnostic, not independent season validation.
- The forward paper ledger preserves the first pre-match forecast for each fixture/stat/line and settles it against later results; it must accumulate a meaningful sample before any betting edge can be considered.
- Model probabilities are not labelled as value bets. No EV recommendation is produced until the model has independent validation, calibration and forward paper-trading evidence.
- Market overround is removed only when both Over and Under prices for the same bookmaker and line are present.
- Odds timestamps are retained so stale prices can be identified.

## Setup

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -e ".[dev]"
pytest
```

## Local commands

Create a CSV with one row per completed match:

```csv
date,home_team,away_team,home_corners,away_corners
2024-08-16,Manchester United,Fulham,4,8
```

Run chronological evaluation:

```bash
football-intelligence evaluate data/matches.csv --min-history 30 --line 9.5 --output evaluation.csv
```

Forecast a fixture:

```bash
football-intelligence predict data/matches.csv --home "Arsenal" --away "Chelsea" --date 2025-01-01
```

## Automation

GitHub Actions runs tests on pushes and pull requests. The daily report workflow runs once per day (07:17 UTC), can also be started manually, and publishes `reports/latest.md`. If `UKODDS_API_KEY` is configured as a repository Actions secret, the report also fetches available pre-match total-corners prices for near-term fixtures.

## Roadmap

1. Build a multi-season Premier League dataset with documented rights and timestamped match statistics.
2. Compare Poisson, negative-binomial, hierarchical and machine-learning models using strict walk-forward tests.
3. Add calibration curves, uncertainty intervals and stability checks.
4. Add possession and passes only when a reliable, licensed source becomes available.
5. Add player-level markets only with timestamped player data and confirmed lineups.
6. Track closing-line value and forward paper results separately from forecast accuracy.
