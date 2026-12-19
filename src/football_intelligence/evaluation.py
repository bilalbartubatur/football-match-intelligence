import numpy as np
import pandas as pd
from scipy.stats import nbinom

from .metrics import brier_score, log_loss, mae, rmse
from .model import HistoricalCornerModel


def walk_forward(frame: pd.DataFrame, min_history: int = 30, line: float = 9.5):
    """Predict each date as a batch using strictly earlier dates only."""
    if min_history < 1:
        raise ValueError("min_history must be at least 1")
    rows = []
    dates = sorted(frame["date"].drop_duplicates())
    for date in dates:
        history = frame[frame["date"] < date]
        fixtures = frame[frame["date"] == date]
        if len(history) < min_history:
            continue
        model = HistoricalCornerModel().fit(history)
        baseline_mean = model.league_home + model.league_away
        size = 1.0 / model.dispersion
        baseline_p = size / (size + baseline_mean)
        baseline_over_probability = float(
            nbinom.sf(int(np.floor(line)), size, baseline_p)
        )

        for fixture in fixtures.itertuples(index=False):
            forecast = model.predict(fixture.home_team, fixture.away_team, lines=(line,))
            actual_total = float(fixture.home_corners + fixture.away_corners)
            rows.append({
                "date": date,
                "home_team": fixture.home_team,
                "away_team": fixture.away_team,
                "actual_total_corners": actual_total,
                "predicted_total_corners": forecast.total_mean,
                "baseline_total_corners": baseline_mean,
                "over_line": line,
                "over_probability": forecast.over_probabilities[line],
                "baseline_over_probability": baseline_over_probability,
                "over_result": float(actual_total > line),
                "training_matches": len(history),
                "fitted_dispersion": forecast.dispersion,
            })
    return pd.DataFrame(rows)


def summarize(results: pd.DataFrame) -> dict:
    if results.empty:
        return {"matches_evaluated": 0}
    summary = {
        "matches_evaluated": len(results),
        "mae_total_corners": mae(
            results.actual_total_corners, results.predicted_total_corners
        ),
        "rmse_total_corners": rmse(
            results.actual_total_corners, results.predicted_total_corners
        ),
        "brier_over": brier_score(results.over_result, results.over_probability),
        "log_loss_over": log_loss(results.over_result, results.over_probability),
        "observed_over_rate": float(results.over_result.mean()),
        "mean_predicted_over_probability": float(results.over_probability.mean()),
    }
    if "baseline_total_corners" in results:
        summary.update({
            "baseline_mae_total_corners": mae(
                results.actual_total_corners, results.baseline_total_corners
            ),
            "baseline_rmse_total_corners": rmse(
                results.actual_total_corners, results.baseline_total_corners
            ),
            "baseline_brier_over": brier_score(
                results.over_result, results.baseline_over_probability
            ),
            "baseline_log_loss_over": log_loss(
                results.over_result, results.baseline_over_probability
            ),
        })
    return summary
