from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import nbinom, poisson

from .metrics import brier_score, log_loss, mae, rmse
from .model import HistoricalTeamCountModel

STAT_COLUMNS = {
    "corners": ("home_corners", "away_corners"),
    "shots": ("home_shots", "away_shots"),
    "shots_on_target": ("home_target", "away_target"),
}


def walk_forward(
    frame: pd.DataFrame,
    min_history: int = 30,
    line: float = 9.5,
    home_column: str = "home_corners",
    away_column: str = "away_corners",
) -> pd.DataFrame:
    """Predict all fixtures on a date using only complete matches from earlier dates."""
    if min_history < 1:
        raise ValueError("min_history must be at least 1")
    if not np.isfinite(line) or line < 0:
        raise ValueError("line must be a finite non-negative number")
    required = {"date", "home_team", "away_team", home_column, away_column}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Evaluation frame missing columns: {sorted(missing)}")
    if frame.empty:
        return pd.DataFrame()

    data = frame.copy()
    data["date"] = pd.to_datetime(data["date"], utc=True, errors="coerce")
    if data["date"].isna().any():
        raise ValueError("Evaluation frame contains invalid dates.")
    data = data.sort_values(["date", "home_team", "away_team"]).reset_index(drop=True)
    rows = []

    for date in data["date"].drop_duplicates():
        history = data[data["date"] < date]
        fixtures = data[data["date"] == date]
        complete_history = history.dropna(subset=[home_column, away_column])
        if len(complete_history) < min_history:
            continue

        model = HistoricalTeamCountModel(home_column, away_column).fit(complete_history)
        baseline_mean = model.league_home + model.league_away
        size = 1.0 / model.dispersion
        baseline_p = size / (size + baseline_mean)
        baseline_over_probability = float(nbinom.sf(int(np.floor(line)), size, baseline_p))

        for fixture in fixtures.dropna(subset=[home_column, away_column]).itertuples(index=False):
            forecast = model.predict(
                fixture.home_team, fixture.away_team, lines=(line,)
            )
            actual_total = float(getattr(fixture, home_column) + getattr(fixture, away_column))
            rows.append({
                "date": date,
                "home_team": fixture.home_team,
                "away_team": fixture.away_team,
                "actual_total": actual_total,
                "predicted_total": forecast.total_mean,
                "baseline_total": baseline_mean,
                "over_line": line,
                "over_probability": forecast.over_probabilities[line],
                "poisson_over_probability": float(
                    poisson.sf(int(np.floor(line)), forecast.total_mean)
                ),
                "baseline_over_probability": baseline_over_probability,
                "over_result": float(actual_total > line),
                "training_matches": len(complete_history),
            })
    return pd.DataFrame(rows)


def summarize(results: pd.DataFrame) -> dict:
    if results.empty:
        return {"matches_evaluated": 0}
    summary = {
        "matches_evaluated": len(results),
        "mae_total": mae(results.actual_total, results.predicted_total),
        "rmse_total": rmse(results.actual_total, results.predicted_total),
        "brier_over": brier_score(results.over_result, results.over_probability),
        "log_loss_over": log_loss(results.over_result, results.over_probability),
        "poisson_brier_over": brier_score(
            results.over_result, results.poisson_over_probability
        ),
        "poisson_log_loss_over": log_loss(
            results.over_result, results.poisson_over_probability
        ),
        "observed_over_rate": float(results.over_result.mean()),
        "mean_predicted_over_probability": float(results.over_probability.mean()),
    }
    if "baseline_total" in results:
        summary.update({
            "baseline_mae_total": mae(results.actual_total, results.baseline_total),
            "baseline_rmse_total": rmse(results.actual_total, results.baseline_total),
            "baseline_brier_over": brier_score(
                results.over_result, results.baseline_over_probability
            ),
            "baseline_log_loss_over": log_loss(
                results.over_result, results.baseline_over_probability
            ),
        })
    return summary
