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
    dispersion: float
    home_sample: int
    away_sample: int


class HistoricalCornerModel:
    """Leakage-safe, recency-weighted team corner model.

    Team attack/defence rates are split by venue and shrunk towards league
    averages. Negative-binomial overdispersion is estimated from the training
    window only. This is still a statistical baseline, not a validated edge.
    """

    def __init__(
        self,
        prior_weight: float = 6.0,
        half_life_days: float = 120.0,
        min_dispersion: float = 0.001,
        max_dispersion: float = 0.60,
    ):
        if prior_weight < 0 or half_life_days <= 0:
            raise ValueError("prior_weight must be >= 0 and half_life_days must be > 0")
        if min_dispersion <= 0 or max_dispersion < min_dispersion:
            raise ValueError("Invalid dispersion bounds")
        self.prior_weight = prior_weight
        self.half_life_days = half_life_days
        self.min_dispersion = min_dispersion
        self.max_dispersion = max_dispersion
        self.history: pd.DataFrame | None = None
        self.weights: pd.Series | None = None
        self.league_home = 0.0
        self.league_away = 0.0
        self.dispersion = 0.10

    def fit(self, history: pd.DataFrame):
        if history.empty:
            raise ValueError("Training history is empty.")
        required = {"date", "home_team", "away_team", "home_corners", "away_corners"}
        missing = required - set(history.columns)
        if missing:
            raise ValueError(f"Training history missing columns: {sorted(missing)}")

        frame = history.copy()
        frame["date"] = pd.to_datetime(frame["date"], utc=True, errors="coerce")
        for column in ("home_corners", "away_corners"):
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame = frame.dropna(subset=list(required))
        frame = frame[(frame.home_corners >= 0) & (frame.away_corners >= 0)]
        if frame.empty:
            raise ValueError("No valid corner observations in training history.")

        latest = frame["date"].max()
        age_days = (latest - frame["date"]).dt.total_seconds() / 86400.0
        weights = np.exp(-np.log(2) * age_days / self.half_life_days)
        self.history = frame.reset_index(drop=True)
        self.weights = pd.Series(weights.to_numpy(), index=self.history.index)

        self.league_home = self._weighted_mean(
            self.history["home_corners"], self.weights
        )
        self.league_away = self._weighted_mean(
            self.history["away_corners"], self.weights
        )

        totals = self.history["home_corners"] + self.history["away_corners"]
        total_mean = self._weighted_mean(totals, self.weights)
        total_var = self._weighted_variance(totals, self.weights, total_mean)
        raw_dispersion = (total_var - total_mean) / max(total_mean**2, 1e-9)
        self.dispersion = float(
            np.clip(raw_dispersion, self.min_dispersion, self.max_dispersion)
        )
        return self

    @staticmethod
    def _weighted_mean(values: pd.Series, weights: pd.Series) -> float:
        denominator = float(weights.sum())
        if denominator <= 0:
            return float(values.mean())
        return float(np.average(values.astype(float), weights=weights))

    @staticmethod
    def _weighted_variance(
        values: pd.Series, weights: pd.Series, mean: float
    ) -> float:
        denominator = float(weights.sum())
        if denominator <= 0:
            return float(values.var(ddof=0))
        return float(np.average((values.astype(float) - mean) ** 2, weights=weights))

    def _rate(self, rows: pd.DataFrame, column: str, prior: float) -> float:
        if rows.empty:
            return float(prior)
        weights = self.weights.loc[rows.index]
        numerator = float((rows[column].astype(float) * weights).sum())
        denominator = float(weights.sum())
        return (numerator + self.prior_weight * prior) / (
            denominator + self.prior_weight
        )

    def predict(
        self, home_team: str, away_team: str, lines=(8.5, 9.5, 10.5)
    ) -> CornerForecast:
        if self.history is None or self.weights is None:
            raise RuntimeError("Call fit() before predict().")
        if home_team == away_team:
            raise ValueError("Home and away teams must be different.")

        home_rows = self.history[self.history["home_team"] == home_team]
        away_rows = self.history[self.history["away_team"] == away_team]

        home_for = self._rate(home_rows, "home_corners", self.league_home)
        home_against = self._rate(home_rows, "away_corners", self.league_away)
        away_for = self._rate(away_rows, "away_corners", self.league_away)
        away_against = self._rate(away_rows, "home_corners", self.league_home)

        home_mean = max(0.1, (home_for + away_against) / 2)
        away_mean = max(0.1, (away_for + home_against) / 2)
        total_mean = home_mean + away_mean

        size = 1.0 / self.dispersion
        probability = size / (size + total_mean)
        over_probabilities = {
            float(line): float(nbinom.sf(int(np.floor(line)), size, probability))
            for line in lines
        }
        return CornerForecast(
            home_mean=home_mean,
            away_mean=away_mean,
            total_mean=total_mean,
            over_probabilities=over_probabilities,
            dispersion=self.dispersion,
            home_sample=len(home_rows),
            away_sample=len(away_rows),
        )
