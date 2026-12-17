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
    """Shrunk home/away for-and-against baseline.

    Dispersion is a provisional starting assumption, not a fitted parameter.
    It must be tuned using training data only before any serious evaluation.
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

    def _rate(self, values: pd.Series, prior: float) -> float:
        return float((values.sum() + self.prior_weight * prior)
                     / (len(values) + self.prior_weight))

    def predict(self, home_team: str, away_team: str, lines=(8.5, 9.5, 10.5)) -> CornerForecast:
        if self.history is None:
            raise RuntimeError("Call fit() before predict().")
        h = self.history[self.history["home_team"] == home_team]
        a = self.history[self.history["away_team"] == away_team]
        # Expected home corners: home team's home attack vs away team's away defence.
        home_for = self._rate(h["home_corners"], self.league_home)
        away_against = self._rate(a["home_corners"], self.league_home)
        # Expected away corners: away team's away attack vs home team's home defence.
        away_for = self._rate(a["away_corners"], self.league_away)
        home_against = self._rate(h["away_corners"], self.league_away)
        home_mean = max(0.1, (home_for + away_against) / 2)
        away_mean = max(0.1, (away_for + home_against) / 2)
        total = home_mean + away_mean
        probabilities = {}
        size = 1.0 / self.dispersion
        p = size / (size + total)
        for line in lines:
            probabilities[float(line)] = float(1.0 - nbinom.cdf(int(np.floor(line)), size, p))
        return CornerForecast(home_mean, away_mean, total, probabilities)
