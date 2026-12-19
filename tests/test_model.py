import pandas as pd
import pytest

from football_intelligence.model import (
    HistoricalCornerModel,
    HistoricalShotsModel,
    HistoricalTeamCountModel,
)


def sample_history():
    dates = pd.date_range("2026-08-01", periods=40, freq="D", tz="UTC")
    rows = []
    for i, date in enumerate(dates):
        rows.append({
            "date": date,
            "home_team": "A",
            "away_team": "B",
            "home_corners": 4 + (i % 5),
            "away_corners": 3 + (i % 4),
            "home_shots": 10 + (i % 8),
            "away_shots": 8 + (i % 7),
        })
    return pd.DataFrame(rows)


def test_forecast_probabilities_are_valid_and_monotonic():
    model = HistoricalCornerModel().fit(sample_history())
    forecast = model.predict("A", "B")

    assert forecast.home_mean > 0
    assert forecast.away_mean > 0
    assert forecast.total_mean == pytest.approx(
        forecast.home_mean + forecast.away_mean
    )
    assert 0 < forecast.dispersion <= 0.60
    assert forecast.home_sample == 40
    assert forecast.away_sample == 40
    assert 0 <= forecast.over_probabilities[8.5] <= 1
    assert (
        forecast.over_probabilities[8.5]
        >= forecast.over_probabilities[9.5]
        >= forecast.over_probabilities[10.5]
    )


def test_generic_shots_model_uses_its_own_columns():
    model = HistoricalShotsModel().fit(sample_history())
    forecast = model.predict("A", "B", lines=(20.5, 23.5))
    assert forecast.total_mean > 0
    assert forecast.over_probabilities[20.5] >= forecast.over_probabilities[23.5]


def test_model_rejects_empty_training_history():
    with pytest.raises(ValueError, match="Training history is empty"):
        HistoricalCornerModel().fit(pd.DataFrame())


def test_model_rejects_fractional_counts():
    frame = sample_history()
    frame["home_corners"] = frame["home_corners"].astype(float)
    frame.loc[0, "home_corners"] = 4.5
    with pytest.raises(ValueError, match="integer counts"):
        HistoricalCornerModel().fit(frame)


def test_generic_model_rejects_same_team_fixture():
    frame = sample_history()
    frame.loc[0, "away_team"] = "A"
    with pytest.raises(ValueError, match="cannot play itself"):
        HistoricalTeamCountModel().fit(frame)
