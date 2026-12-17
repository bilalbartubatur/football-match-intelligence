# Football Match Intelligence

A pre-match football statistics forecasting research bot. Version 0.1 starts with total-corners forecasts.

## Scope and safeguards
- Uses only matches dated strictly before the target fixture date.
- Walk-forward evaluation is chronological, not a random split.
- Fixtures on the same date are predicted as a batch so same-day results cannot leak.
- Forecast quality is reported separately from betting profitability.
- No automated betting, bookmaker account access, or guaranteed-profit claims.
- Use only lawfully obtained, licensed data.

## Setup
Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

## Data format
Create `data/matches.csv` with these columns:

```csv
date,home_team,away_team,home_corners,away_corners
2024-08-16,Manchester United,Fulham,4,8
```

Use one row per completed match. The date must be the fixture date. Do not include live or post-match information in pre-match features. Do not commit proprietary provider data to this public repository.

## Run an evaluation
```bash
football-intelligence evaluate data/matches.csv --min-history 30 --line 9.5 --output evaluation.csv
```

This writes one out-of-sample prediction per eligible fixture to `evaluation.csv` and prints MAE/RMSE for total corners.

## Forecast a future fixture
```bash
football-intelligence predict data/matches.csv --home "Arsenal" --away "Chelsea" --date 2025-01-01
```

The forecast uses only records dated before the supplied date. The output includes expected home, away and total corners plus provisional over probabilities for 8.5, 9.5 and 10.5.

## Model status
The baseline uses shrunk home/away team corner-for and corner-against averages and a provisional negative-binomial count distribution. Its dispersion parameter is currently a starting assumption, not an empirically fitted value. It must be tuned using training data only and compared against simple baselines before drawing conclusions.

## Evaluation principles
- Count forecasts: MAE and RMSE.
- Probability forecasts: Brier score, log loss and calibration.
- Betting research (future separate layer): remove bookmaker margin, compare with closing lines, track expected value, drawdown and uncertainty. ROI alone is insufficient.
- Never use random cross-validation for time-dependent match data.

## Roadmap
1. Validate data and the leakage-safe walk-forward baseline.
2. Fit count-distribution parameters inside each training window.
3. Add team shots after the corners baseline is properly evaluated.
4. Add tactical style, matchup, lineup, rest and weather features only when timestamped pre-match data is available.
5. Add a separate odds/market evaluation layer.
