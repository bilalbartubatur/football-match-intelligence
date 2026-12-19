import pytest

from football_intelligence.odds import (
    UKOddsClient,
    match_event,
    normalize_team,
    remove_overround,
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


def test_total_corner_odds_parser_ignores_other_corner_markets():
    client = UKOddsClient("test-key")
    client._get_json = lambda path, params: {
        "captured_at": "2026-12-19T10:00:00Z",
        "markets": [
            {
                "market_name": "Total Corners",
                "selections": [
                    {"selection_name": "Over 9.5", "line": "9.5", "odds": 1.25,
                     "bookmaker_name": "Book A", "status": "Active"},
                    {"selection_name": "Under 9.5", "line": "9.5", "odds": 4.5,
                     "bookmaker_name": "Book A", "status": "Active"},
                    {"selection_name": "Over 9.0", "line": "9.0", "odds": 1.3,
                     "bookmaker_name": "Book A", "status": "Active"},
                ],
            },
            {
                "market_name": "Total Corners 3-Way",
                "selections": [
                    {"selection_name": "Over 9.5", "line": "9.5", "odds": 1.2,
                     "bookmaker_name": "Book A", "status": "Active"},
                ],
            },
            {
                "market_name": "Total Corners - 1st Half",
                "selections": [
                    {"selection_name": "Over 4.5", "line": "4.5", "odds": 1.3,
                     "bookmaker_name": "Book A", "status": "Active"},
                ],
            },
            {
                "market_name": "Total Home Corners",
                "selections": [
                    {"selection_name": "Over 5.5", "line": "5.5", "odds": 1.4,
                     "bookmaker_name": "Book A", "status": "Active"},
                ],
            },
        ],
    }
    records = client.total_corner_odds("evt_test")
    assert len(records) == 2
    with pytest.raises(ValueError, match="event ID"):
        client.total_corner_odds("../invalid")
    assert {record["selection"] for record in records} == {"Over", "Under"}
    assert all(record["captured_at"] == "2026-12-19T10:00:00Z" for record in records)
