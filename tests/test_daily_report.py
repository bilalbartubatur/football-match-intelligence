import pandas as pd

from scripts.daily_report import parse_source_kickoff, prepare_stat_history


def test_source_kickoff_converts_fixed_utc_plus_one_to_uk_and_turkey():
    kickoff = parse_source_kickoff("2026-12-19", "13:30")
    assert kickoff.isoformat() == "2026-12-19T12:30:00+00:00"


def test_shots_on_target_greater_than_shots_is_excluded():
    results = pd.DataFrame([
        {
            "date": "2026-08-01",
            "home": "A",
            "away": "B",
            "home_target": 6,
            "away_target": 3,
            "home_shots": 5,
            "away_shots": 4,
        },
        {
            "date": "2026-08-02",
            "home": "C",
            "away": "D",
            "home_target": 3,
            "away_target": 2,
            "home_shots": 5,
            "away_shots": 4,
        },
    ])
    history, coverage = prepare_stat_history(
        results,
        "home_target",
        "away_target",
        pd.Timestamp("2026-09-01", tz="UTC"),
    )
    assert len(history) == 1
    assert history.iloc[0]["home_team"] == "C"
    assert coverage["invalid_values"] == 1
