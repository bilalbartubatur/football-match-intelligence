import pandas as pd

from football_intelligence.evaluation import walk_forward


def test_same_date_fixtures_are_predicted_from_prior_dates_only():
    dates = pd.date_range("2024-01-01", periods=35, freq="D", tz="UTC")
    rows = [
        {
            "date": date,
            "home_team": "A",
            "away_team": "B",
            "home_corners": 5,
            "away_corners": 4,
        }
        for date in dates
    ]
    same_day = pd.Timestamp("2024-02-10", tz="UTC")
    rows.extend([
        {"date": same_day, "home_team": "A", "away_team": "C",
         "home_corners": 4, "away_corners": 3},
        {"date": same_day, "home_team": "B", "away_team": "C",
         "home_corners": 3, "away_corners": 5},
    ])
    result = walk_forward(pd.DataFrame(rows), min_history=30)
    assert len(result) == 2
    assert result.iloc[0].date == result.iloc[1].date
