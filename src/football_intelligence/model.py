from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import nbinom


@dataclass
class CornerForecast:
    home_mean: float
    away_mean: float
    total_mean: float
    over_probabilities: dict[float, float]


class HistoricalCornerModel:
    """Simple shrunk home/away for-and-against baseline.

    The prior is a league average computed from the supplied training window only.
    Dispersion is provisional and should be tuned inside each training window.
    """

    def __init__(self, prior_weight: float = 5.0, dispersion: float = 0.18):
        if prior_weight < 0 or dispersion <= 0:
            raise ValueError("prior_weight must be >= 0 and dispersion must be > 0")
        self.prior_weight = prior_weight
        self.dispersion = dispersion
        self.history: pd.DataFrame | None = None
        self.league_home = 0.0
        self.league_away = 0.0

    def fit(self, history: pd.DataFrame):
        if history.empty:
            raise ValueError("Training history is empty.")
        self.history = history.copy()
        self.league_home = float(history["home_corners"].mean())
        self.league_away = float(history["away_corners"].mean())
        return self

    def _shrunk(self, observed: float, count: int, prior: float) -> float:
        return (observed + self.prior_weight * prior) / (count + self.prior_weight)

    def _team_rates(self, team: str) -> tuple[float, float]:
        assert self.history is not None
        home = self.history[self.history["home_team"] == team]
        away = self.history[self.history["away_team"] == team]
        home_for = self._shrunk(float(home["home_corners"].sum()), len(home), self.league_home)
        home_against = self._shrunk(float(home["away_corners"].sum()), len(home), self.league_away)
        away_for = self._shrunk(float(away["away_corners"].sum()), len(away), self.league_away)
        away_against = self._shrunk(float(away["home_corners"].sum()), len(away), self.league_home)
        return (home_for, home_against) if len(home) >= len(away) else (away_for, away_against)

    def predict(self, home_team: str, away_team: str, lines=(8.5, 9.5, 10.5)) -> CornerForecast:
        if self.history is None:
            raise RuntimeError("Call fit() before predict().")
        h_for, h_against = self._team_rates(home_team)
        a_for, a_against = self._team_rates(away_team)
        home_mean = max(0.1, (h_for + a_against) / 2)
        away_mean = max(0.1, (a_for + h_against) / 2)
        total = home_mean + away_mean
        probabilities = {}
        # Moment-matched negative binomial approximation to total corners.
        size = 1.0 / self.dispersion
        p = size / (size + total * (1.0 + self.dispersion))
        for line in lines:
            threshold = int(np.floor(line))
            probabilities[float(line)] = float(1.0 - nbinom.cdf(threshold, size, p))
        return CornerForecast(home_mean, away_mean, total, probabilities)
