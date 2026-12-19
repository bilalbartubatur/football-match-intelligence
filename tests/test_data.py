import pandas as pd
import pytest

from football_intelligence.data import load_matches


def test_load_matches_validates_integer_counts(tmp_path):
    path = tmp_path / "matches.csv"
    pd.DataFrame([{
        "date": "2026-08-01",
        "home_team": "A",
        "away_team": "B",
        "home_corners": 5,
        "away_corners": 4,
    }]).to_csv(path, index=False)
    result = load_matches(path)
    assert len(result) == 1


def test_load_matches_rejects_fractional_counts(tmp_path):
    path = tmp_path / "matches.csv"
    pd.DataFrame([{
        "date": "2026-08-01",
        "home_team": "A",
        "away_team": "B",
        "home_corners": 5.5,
        "away_corners": 4,
    }]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="integer counts"):
        load_matches(path)
