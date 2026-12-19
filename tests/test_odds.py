import pytest

from football_intelligence.odds import (
    match_event,
    normalize_team,
    remove_overround,
    UKOddsClient,
)


def test_team_aliases_match_provider_names():
    assert normalize_team("Man City") == normalize_team("Manchester City")
    assert normalize_team("Nott'm Forest") == normalize_team("Nottingham Forest")
    assert normalize_team("Hull") == normalize_team("Hull City")


def test_match_event_requires_exact_home_away_order():
    events = [{
        "event_id": "evt_1",
        "home_team": "Manchester City",
        "away_team": "Hull City",
    }]
    assert match_event(events, "Man City", "Hull") == events[0]
    assert match_event(events, "Hull", "Man City") is None


def test_remove_overround_requires_both_prices():
    assert remove_overround(2.0, 2.0) == pytest.approx(0.5)
    assert remove_overround(1.25, 4.5) == pytest.approx(
        (1 / 1.25) / ((1 / 1.25) + (1 / 4.5))
    )
    with pytest.raises(ValueError):
        remove_overround(1.0, 2.0)


def test_odds_client_rejects_blank_api_key():
    with pytest.raises(ValueError, match="API key"):
        UKOddsClient("")
