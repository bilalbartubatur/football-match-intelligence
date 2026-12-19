import pandas as pd

from football_intelligence.model import HistoricalCornerModel
from football_intelligence.paper import add_predictions, settle_predictions, summarize_paper


def _model():
    dates = pd.date_range("2026-08-01", periods=35, freq="D", tz="UTC")
    history = pd.DataFrame([
        {
            "date": date,
            "home_team": "A",
            "away_team": "B",
            "home_corners": 5,
            "away_corners": 4,
        }
        for date in dates
    ])
    return HistoricalCornerModel().fit(history)


def test_paper_predictions_are_recorded_once_and_later_settled():
    config = {
        "corners": {"home": "home_corners", "away": "away_corners", "line": 9.5}
    }
    fixtures = pd.DataFrame([{
        "date": pd.Timestamp("2026-12-20", tz="UTC"),
        "home": "A",
        "away": "B",
        "kickoff_utc": pd.Timestamp("2026-12-20T15:00:00Z"),
    }])
    model = _model()
    ledger = add_predictions(
        pd.DataFrame(),
        fixtures,
        {"corners": model},
        config,
        "2026-12-19T10:00:00Z",
    )
    repeated = add_predictions(
        ledger,
        fixtures,
        {"corners": model},
        config,
        "2026-12-19T11:00:00Z",
    )
    assert len(repeated) == 1
    assert repeated.iloc[0]["model_version"] == "venue-split-shrunk-nb-v1"
    assert repeated.iloc[0]["captured_at_utc"] == "2026-12-19T10:00:00Z"

    results = pd.DataFrame([{
        "date": "2026-12-20",
        "home": "A",
        "away": "B",
        "home_corners": 6,
        "away_corners": 5,
    }])
    settled = settle_predictions(
        repeated, results, config, "2026-12-20T17:00:00Z"
    )
    assert settled.iloc[0]["actual_total"] == 11
    assert settled.iloc[0]["over_result"] == 1
    assert summarize_paper(settled)["corners"]["matches_settled"] == 1


def test_paper_ledger_does_not_settle_missing_statistics():
    config = {
        "corners": {"home": "home_corners", "away": "away_corners", "line": 9.5}
    }
    ledger = pd.DataFrame([{
        "date": "2026-12-20",
        "home_team": "A",
        "away_team": "B",
        "stat": "corners",
        "line": 9.5,
        "actual_total": pd.NA,
    }])
    results = pd.DataFrame([{
        "date": "2026-12-20",
        "home": "A",
        "away": "B",
        "home_corners": pd.NA,
        "away_corners": 4,
    }])
    settled = settle_predictions(ledger, results, config, "2026-12-20T17:00:00Z")
    assert pd.isna(settled.iloc[0]["actual_total"])
