import pandas as pd

from football_intelligence.evaluation import summarize, walk_forward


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
    frame = pd.DataFrame(rows)

    result = walk_forward(frame, min_history=30)
    same_day_result = result[result["date"] == same_day]
    assert len(same_day_result) == 2
    assert "baseline_total" in same_day_result.columns
    assert summarize(result)["matches_evaluated"] == len(result)

    changed = frame.copy()
    same_day_mask = changed["date"] == same_day
    changed.loc[same_day_mask, "home_corners"] = [100, 200]
    changed.loc[same_day_mask, "away_corners"] = [150, 250]
    changed_result = walk_forward(changed, min_history=30)
    changed_same_day_result = changed_result[changed_result["date"] == same_day]

    columns = ["predicted_total", "over_probability"]
    pd.testing.assert_frame_equal(
        same_day_result[columns].reset_index(drop=True),
        changed_same_day_result[columns].reset_index(drop=True),
    )


def test_walk_forward_supports_other_count_statistics():
    dates = pd.date_range("2024-01-01", periods=36, freq="D", tz="UTC")
    frame = pd.DataFrame([
        {
            "date": date,
            "home_team": "A",
            "away_team": "B",
            "home_shots": 12,
            "away_shots": 10,
        }
        for date in dates
    ])
    result = walk_forward(
        frame,
        min_history=30,
        line=23.5,
        home_column="home_shots",
        away_column="away_shots",
    )
    assert len(result) == 6
    assert result["predicted_total"].notna().all()
