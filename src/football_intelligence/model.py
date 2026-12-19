from __future__ import annotations

from dataclasses import dataclass
from math import floor, isfinite

import numpy as np
import pandas as pd
from scipy.stats import nbinom


@dataclass(frozen=True)
class CountForecast:
    home_mean: float
    away_mean: float
    total_mean: float
    over_probabilities: dict[float, float]
    dispersion: float
    home_sample: int
    away_sample: int


class HistoricalTeamCountModel:
    """Venue-split, recency-weighted count model with empirical-Bayes shrinkage.

    The model is deliberately a transparent baseline. Its probabilities must
    not be treated as betting edges without independent validation/calibration.
    """

    def __init__(
        self,
        home_column: str = "home_corners",
        away_column: str = "away_corners",
        prior_weight: float = 6.0,
        half_life_days: float = 120.0,
        min_dispersion: float = 0.001,
        max_dispersion: float = 0.60,
    ):
        if not home_column or not away_column or home_column == away_column:
            raise ValueError("Distinct home and away statistic columns are required.")
        if not isfinite(prior_weight) or prior_weight < 0:
            raise ValueError("prior_weight must be finite and >= 0.")
        if not isfinite(half_life_days) or half_life_days <= 0:
            raise ValueError("half_life_days must be finite and > 0.")
        if (
            not isfinite(min_dispersion)
            or not isfinite(max_dispersion)
            or min_dispersion <= 0
            or max_dispersion < min_dispersion
        ):
            raise ValueError("Invalid dispersion bounds.")
        self.home_column = home_column
        self.away_column = away_column
        self.prior_weight = float(prior_weight)
        self.half_life_days = float(half_life_days)
        self.min_dispersion = float(min_dispersion)
        self.max_dispersion = float(max_dispersion)
        self.history: pd.DataFrame | None = None
        self.weights: pd.Series | None = None
        self.league_home = 0.0
        self.league_away = 0.0
        self.dispersion = self.min_dispersion

    def fit(self, history: pd.DataFrame) -> HistoricalTeamCountModel:
        required = {"date", "home_team", "away_team", self.home_column, self.away_column}
        missing = required - set(history.columns)
        if missing:
            raise ValueError(f"Training history missing columns: {sorted(missing)}")
        if history.empty:
            raise ValueError("Training history is empty.")

        frame = history[list(required)].copy()
        frame["date"] = pd.to_datetime(frame["date"], utc=True, errors="coerce")
        if frame["date"].isna().any():
            raise ValueError("Training history contains invalid dates.")

        for column in ("home_team", "away_team"):
            frame[column] = frame[column].astype("string").str.strip()
            if frame[column].isna().any() or frame[column].eq("").any():
                raise ValueError(f"{column} contains blank team names.")
        if frame["home_team"].eq(frame["away_team"]).any():
            raise ValueError("A team cannot play itself.")

        key = ["date", "home_team", "away_team"]
        if frame.duplicated(key).any():
            raise ValueError("Duplicate fixture rows found in training history.")

        for column in (self.home_column, self.away_column):
            original = frame[column]
            numeric = pd.to_numeric(original, errors="coerce")
            invalid_text = original.notna() & numeric.isna()
            if invalid_text.any():
                raise ValueError(f"{column} contains non-numeric observations.")
            finite = numeric.dropna().to_numpy(dtype=float)
            if not np.isfinite(finite).all():
                raise ValueError(f"{column} contains non-finite observations.")
            if (finite < 0).any() or not np.equal(finite, np.floor(finite)).all():
                raise ValueError(f"{column} must contain non-negative integer counts.")
            frame[column] = numeric

        frame = frame.dropna(subset=[self.home_column, self.away_column])
        if frame.empty:
            raise ValueError("No complete count observations in training history.")
        frame = frame.sort_values("date").reset_index(drop=True)

        latest = frame["date"].max()
        age_days = (latest - frame["date"]).dt.total_seconds() / 86400.0
        weights = np.exp(-np.log(2.0) * age_days / self.half_life_days)
        self.history = frame
        self.weights = pd.Series(weights, index=frame.index, dtype=float)

        self.league_home = self._weighted_mean(frame[self.home_column], self.weights)
        self.league_away = self._weighted_mean(frame[self.away_column], self.weights)
        totals = frame[self.home_column] + frame[self.away_column]
        total_mean = self._weighted_mean(totals, self.weights)
        total_variance = self._weighted_variance(totals, self.weights, total_mean)
        raw_dispersion = (total_variance - total_mean) / max(total_mean**2, 1e-9)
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
        if self.weights is None:
            raise RuntimeError("Model weights are unavailable; call fit() first.")
        weights = self.weights.loc[rows.index]
        denominator = float(weights.sum())
        if denominator <= 0:
            return float(prior)
        numerator = float((rows[column].astype(float) * weights).sum())
        return (numerator + self.prior_weight * prior) / (
            denominator + self.prior_weight
        )

    def predict(
        self,
        home_team: str,
        away_team: str,
        lines: tuple[float, ...] = (8.5, 9.5, 10.5),
    ) -> CountForecast:
        if self.history is None or self.weights is None:
            raise RuntimeError("Call fit() before predict().")
        home_team = str(home_team).strip()
        away_team = str(away_team).strip()
        if not home_team or not away_team or home_team == away_team:
            raise ValueError("Distinct, non-empty home and away teams are required.")
        clean_lines = tuple(float(line) for line in lines)
        if not clean_lines or any(not isfinite(line) or line < 0 for line in clean_lines):
            raise ValueError("Prediction lines must be finite non-negative numbers.")

        home_rows = self.history[self.history["home_team"] == home_team]
        away_rows = self.history[self.history["away_team"] == away_team]

        home_for = self._rate(home_rows, self.home_column, self.league_home)
        home_against = self._rate(home_rows, self.away_column, self.league_away)
        away_for = self._rate(away_rows, self.away_column, self.league_away)
        away_against = self._rate(away_rows, self.home_column, self.league_home)

        home_mean = max(0.01, (home_for + away_against) / 2.0)
        away_mean = max(0.01, (away_for + home_against) / 2.0)
        total_mean = home_mean + away_mean

        size = 1.0 / self.dispersion
        probability = size / (size + total_mean)
        over_probabilities = {
            line: float(nbinom.sf(floor(line), size, probability))
            for line in clean_lines
        }
        return CountForecast(
            home_mean=home_mean,
            away_mean=away_mean,
            total_mean=total_mean,
            over_probabilities=over_probabilities,
            dispersion=self.dispersion,
            home_sample=len(home_rows),
            away_sample=len(away_rows),
        )


class HistoricalCornerModel(HistoricalTeamCountModel):
    def __init__(self, **kwargs):
        super().__init__("home_corners", "away_corners", **kwargs)


class HistoricalShotsModel(HistoricalTeamCountModel):
    def __init__(self, **kwargs):
        super().__init__("home_shots", "away_shots", **kwargs)


class HistoricalShotsOnTargetModel(HistoricalTeamCountModel):
    def __init__(self, **kwargs):
        super().__init__("home_target", "away_target", **kwargs)
