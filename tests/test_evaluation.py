import pandas as pd

from football_intelligence.evaluation import walk_forward


def test_same_date_fixtures_are_predicted_from_prior_dates_only():
    rows = []
    for day in range(1, 36):
        rows.append({
            "date": pd.Timestamp(f"2024-01-{day:02d}", tz="UTC"),
            "home_team": "A", "away_team": "B",
            "home_corners": 5, "away_corners": 4,
        })
    rows.append({
        "date": pd.Timestamp("2024-02-05", tz="UTC"),
        "home_team": "A", "away_team": "C",
        "home_corners": 4, "away_corners": 3,
    })
    rows.append({
        "date": pd.Timestamp("2024-02-05", tz="UTC"),
        "home_team": "B", "away_team": "C",
        "home_corners": 3, "away_corners": 5,
    })
    result = walk_forward(pd.DataFrame(rows), min_history=30)
    assert len(result) == 2
    assert result.iloc[0].date == result.iloc[1].date
