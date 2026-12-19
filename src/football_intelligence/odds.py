from __future__ import annotations

import json
import re
import time
from datetime import date
from math import isfinite
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://api.ukoddsapi.com"
USER_AGENT = "football-match-intelligence/1.0"
ALIASES = {
    "manchester city": "man city",
    "manchester united": "man utd",
    "nottingham forest": "nottm forest",
    "nott m forest": "nottm forest",
    "tottenham hotspur": "spurs",
    "afc bournemouth": "bournemouth",
    "bournemouth afc": "bournemouth",
    "hull city": "hull",
    "coventry city": "coventry",
    "ipswich town": "ipswich",
    "leeds united": "leeds",
    "newcastle united": "newcastle",
    "west ham united": "west ham",
    "brighton and hove albion": "brighton",
}


class OddsAPIError(RuntimeError):
    """Raised when the optional bookmaker odds provider cannot be queried."""


def normalize_team(name: str) -> str:
    value = str(name).strip().lower()
    value = re.sub(r"[^a-z0-9 ]+", " ", value)
    value = " ".join(value.split())
    return ALIASES.get(value, value)


class UKOddsClient:
    """Free-tier compatible UK Odds API client; never invents missing prices."""

    def __init__(self, api_key: str, base_url: str = BASE_URL, timeout: int = 20):
        if not api_key or not api_key.strip():
            raise ValueError("A UK Odds API key is required.")
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get_json(self, path: str, params: dict | None = None) -> dict:
        query = f"?{urlencode(params)}" if params else ""
        request = Request(
            f"{self.base_url}{path}{query}",
            headers={
                "X-Api-Key": self.api_key,
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
        )
        last_error = None
        for attempt in range(3):
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                if not isinstance(payload, dict):
                    raise OddsAPIError("Odds provider returned a non-object JSON payload.")
                return payload
            except HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
                if exc.code == 429 or 500 <= exc.code < 600:
                    last_error = OddsAPIError(f"Odds provider HTTP {exc.code}: {detail}")
                    if attempt < 2:
                        time.sleep(2**attempt)
                        continue
                raise OddsAPIError(f"Odds provider HTTP {exc.code}: {detail}") from exc
            except (URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt < 2:
                    time.sleep(2**attempt)
                    continue
                break
        raise OddsAPIError(f"Odds provider request failed: {last_error}") from last_error

    def list_prematch_events(self, start: date, end: date) -> list[dict]:
        payload = self._get_json(
            "/v1/football/events",
            {
                "from": start.isoformat(),
                "to": end.isoformat(),
                "league": "Premier League",
                "per_page": 200,
            },
        )
        events = payload.get("events", [])
        if not isinstance(events, list):
            raise OddsAPIError("Odds provider event response has an invalid events field.")
        return [
            event for event in events
            if isinstance(event, dict)
            and event.get("event_id")
            and event.get("home_team")
            and event.get("away_team")
        ]

    def total_corner_odds(self, event_id: str) -> list[dict]:
        if not re.fullmatch(r"evt_[A-Za-z0-9]+", str(event_id)):
            raise ValueError("Invalid odds-provider event ID.")
        payload = self._get_json(
            f"/v1/football/events/{event_id}/odds",
            {
                "package": "core",
                "market": "corner",
                "odds_format": "decimal",
                "best_only": "false",
            },
        )
        markets = payload.get("markets", [])
        if not isinstance(markets, list):
            raise OddsAPIError("Odds provider market response has an invalid markets field.")

        captured_at = payload.get("captured_at")
        records = []
        for market in markets:
            if not isinstance(market, dict):
                continue
            market_name = str(market.get("market_name", ""))
            normalized_market = market_name.casefold()
            if "total corner" not in normalized_market:
                continue
            excluded_market_terms = (
                "3-way",
                "handicap",
                "1st half",
                "first half",
                "2nd half",
                "second half",
                "home",
                "away",
            )
            if any(term in normalized_market for term in excluded_market_terms):
                continue
            for selection in market.get("selections", []):
                if not isinstance(selection, dict):
                    continue
                selection_name = str(selection.get("selection_name", "")).strip()
                match = re.match(r"^(over|under)\s+([0-9]+(?:\.[0-9]+)?)$", selection_name, re.IGNORECASE)
                if not match:
                    continue
                line_value = selection.get("line")
                if line_value in (None, ""):
                    line_value = match.group(2)
                try:
                    line = float(line_value)
                    odds = float(selection.get("odds"))
                except (TypeError, ValueError):
                    continue
                if (
                    not isfinite(line)
                    or line < 0
                    or abs((line % 1) - 0.5) > 1e-9
                    or not isfinite(odds)
                    or odds <= 1
                ):
                    continue
                if str(selection.get("status", "Active")).casefold() not in {"active", "open"}:
                    continue
                records.append({
                    "market_name": market_name,
                    "selection": match.group(1).title(),
                    "line": line,
                    "odds": odds,
                    "bookmaker_code": selection.get("bookmaker_code"),
                    "bookmaker_name": selection.get("bookmaker_name", "Unknown"),
                    "captured_at": selection.get("updated_at") or captured_at,
                })
        return records


def match_event(events: list[dict], home: str, away: str) -> dict | None:
    home_key = normalize_team(home)
    away_key = normalize_team(away)
    matches = [
        event for event in events
        if normalize_team(event.get("home_team", "")) == home_key
        and normalize_team(event.get("away_team", "")) == away_key
    ]
    return matches[0] if len(matches) == 1 else None


def remove_overround(over_odds: float, under_odds: float) -> float:
    """Return two-way no-vig probability for Over, requiring both prices."""
    if (
        not isfinite(over_odds)
        or not isfinite(under_odds)
        or over_odds <= 1
        or under_odds <= 1
    ):
        raise ValueError("Both decimal odds must be finite and greater than 1.")
    over_implied = 1.0 / over_odds
    under_implied = 1.0 / under_odds
    return over_implied / (over_implied + under_implied)
