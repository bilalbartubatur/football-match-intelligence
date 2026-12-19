from __future__ import annotations

from pathlib import Path

import pandas as pd
from scipy.stats import nbinom, poisson

from .metrics import brier_score, log_loss, mae, rmse

PAPER_COLUMNS = [
    "captured_at_utc",
    "kickoff_utc",
    "date",
    "home_team",
    "away_team",
    "stat",
    "model_version",
    "line",
    "predicted_home",
    "predicted_away",
    "predicted_total",
    "over_probability",
    "poisson_over_probability",
    "baseline_total",
    "baseline_over_probability",
    "dispersion",
    "training_matches",
    "home_sample",
    "away_sample",
    "actual_home",
    "actual_away",
    "actual_total",
    "over_result",
    "settled_at_utc",
]


def _complete_ledger(ledger: pd.DataFrame) -> pd.DataFrame:
    completed = ledger.copy()
    for column in PAPER_COLUMNS:
        if column not in completed:
            completed[column] = pd.NA
    completed["model_version"] = completed["model_version"].fillna(
        "venue-split-shrunk-nb-v1"
    )
    return completed[PAPER_COLUMNS].copy()


def load_ledger(path: str | Path) -> pd.DataFrame:
    file_path = Path(path)
    if not file_path.exists():
        return _complete_ledger(pd.DataFrame())
    return _complete_ledger(pd.read_csv(file_path))


def settle_predictions(
    ledger: pd.DataFrame,
    results: pd.DataFrame,
    stat_config: dict,
    settled_at_utc: str,
) -> pd.DataFrame:
    """Settle saved forecasts only when a completed source result is available."""
    ledger = _complete_ledger(ledger)
    if ledger.empty or results.empty:
        return ledger

    source = results.copy()
    source["date"] = pd.to_datetime(source["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    source["home"] = source["home"].astype("string").str.strip()
    source["away"] = source["away"].astype("string").str.strip()
    source = source.dropna(subset=["date", "home", "away"])
    source = source.drop_duplicates(subset=["date", "home", "away"])
    updated = _complete_ledger(ledger)

    for index, prediction in updated.iterrows():
        if pd.notna(prediction["actual_total"]):
            continue
        config = stat_config.get(str(prediction["stat"]))
        if config is None:
            continue
        match = source[
            (source["date"] == str(prediction["date"]))
            & (source["home"] == str(prediction["home_team"]))
            & (source["away"] == str(prediction["away_team"]))
        ]
        if len(match) != 1:
            continue
        result = match.iloc[0]
        home_value = pd.to_numeric(result.get(config["home"]), errors="coerce")
        away_value = pd.to_numeric(result.get(config["away"]), errors="coerce")
        if pd.isna(home_value) or pd.isna(away_value):
            continue
        if (
            not float(home_value).is_integer()
            or not float(away_value).is_integer()
            or home_value < 0
            or away_value < 0
        ):
            continue
        actual_total = float(home_value + away_value)
        updated.at[index, "actual_home"] = float(home_value)
        updated.at[index, "actual_away"] = float(away_value)
        updated.at[index, "actual_total"] = actual_total
        updated.at[index, "over_result"] = float(
            actual_total > float(prediction["line"])
        )
        updated.at[index, "settled_at_utc"] = settled_at_utc
    return updated.drop_duplicates(
        subset=["date", "home_team", "away_team", "stat", "line"],
        keep="first",
    )[PAPER_COLUMNS]


def add_predictions(
    ledger: pd.DataFrame,
    fixtures: pd.DataFrame,
    models: dict,
    stat_config: dict,
    captured_at_utc: str,
) -> pd.DataFrame:
    """Record the first forecast per fixture/stat/line; never overwrite it."""
    updated = _complete_ledger(ledger)
    existing = set()
    if not updated.empty:
        existing = {
            (
                str(row.date),
                str(row.home_team),
                str(row.away_team),
                str(row.stat),
                float(row.line),
            )
            for row in updated.itertuples(index=False)
            if pd.notna(row.line)
        }

    new_rows = []
    for fixture in fixtures.itertuples(index=False):
        match_date = pd.Timestamp(fixture.date).strftime("%Y-%m-%d")
        for stat, config in stat_config.items():
            model = models.get(stat)
            if model is None:
                continue
            line = float(config["line"])
            key = (match_date, str(fixture.home), str(fixture.away), stat, line)
            if key in existing:
                continue
            forecast = model.predict(
                str(fixture.home), str(fixture.away), lines=(line,)
            )
            baseline_mean = model.league_home + model.league_away
            size = 1.0 / model.dispersion
            baseline_p = size / (size + baseline_mean)
            baseline_over = float(nbinom.sf(int(line // 1), size, baseline_p))
            poisson_over = float(poisson.sf(int(line // 1), forecast.total_mean))
            new_rows.append({
                "captured_at_utc": captured_at_utc,
                "kickoff_utc": fixture.kickoff_utc.isoformat(),
                "date": match_date,
                "home_team": str(fixture.home),
                "away_team": str(fixture.away),
                "stat": stat,
                "model_version": "venue-split-shrunk-nb-v1",
                "line": line,
                "predicted_home": forecast.home_mean,
                "predicted_away": forecast.away_mean,
                "predicted_total": forecast.total_mean,
                "over_probability": forecast.over_probabilities[line],
                "poisson_over_probability": poisson_over,
                "baseline_total": baseline_mean,
                "baseline_over_probability": baseline_over,
                "dispersion": forecast.dispersion,
                "training_matches": len(model.history),
                "home_sample": forecast.home_sample,
                "away_sample": forecast.away_sample,
                "actual_home": pd.NA,
                "actual_away": pd.NA,
                "actual_total": pd.NA,
                "over_result": pd.NA,
                "settled_at_utc": pd.NA,
            })
            existing.add(key)

    if new_rows:
        updated = pd.concat([updated, pd.DataFrame(new_rows)], ignore_index=True)
    return updated.drop_duplicates(
        subset=["date", "home_team", "away_team", "stat", "line"],
        keep="first",
    )[PAPER_COLUMNS]


def summarize_paper(ledger: pd.DataFrame) -> dict:
    """Evaluate forward paper forecasts separately from retrospective backtests."""
    summaries = {}
    if ledger.empty:
        return summaries
    settled = ledger.dropna(subset=[
        "actual_total",
        "over_result",
        "predicted_total",
        "over_probability",
        "baseline_total",
        "baseline_over_probability",
        "poisson_over_probability",
    ])
    for stat, rows in settled.groupby("stat"):
        if rows.empty:
            continue
        summaries[str(stat)] = {
            "matches_settled": len(rows),
            "mae_total": mae(rows["actual_total"], rows["predicted_total"]),
            "rmse_total": rmse(rows["actual_total"], rows["predicted_total"]),
            "brier_over": brier_score(rows["over_result"], rows["over_probability"]),
            "log_loss_over": log_loss(rows["over_result"], rows["over_probability"]),
            "baseline_mae_total": mae(rows["actual_total"], rows["baseline_total"]),
            "baseline_brier_over": brier_score(
                rows["over_result"], rows["baseline_over_probability"]
            ),
            "poisson_brier_over": brier_score(
                rows["over_result"], rows["poisson_over_probability"]
            ),
        }
    return summaries
