import numpy as np


def _paired_arrays(actual, predicted):
    y = np.asarray(actual, dtype=float)
    p = np.asarray(predicted, dtype=float)
    if y.size == 0 or p.size == 0 or y.shape != p.shape:
        raise ValueError("Actual and predicted arrays must be non-empty and have equal shapes.")
    if not np.isfinite(y).all() or not np.isfinite(p).all():
        raise ValueError("Metrics cannot be calculated from non-finite values.")
    return y, p


def mae(actual, predicted) -> float:
    y, p = _paired_arrays(actual, predicted)
    return float(np.mean(np.abs(y - p)))


def rmse(actual, predicted) -> float:
    y, p = _paired_arrays(actual, predicted)
    return float(np.sqrt(np.mean((y - p) ** 2)))


def brier_score(actual, probability) -> float:
    y, p = _paired_arrays(actual, probability)
    if ((y < 0) | (y > 1)).any() or ((p < 0) | (p > 1)).any():
        raise ValueError("Brier score inputs must be probabilities in [0, 1].")
    return float(np.mean((p - y) ** 2))


def log_loss(actual, probability, eps: float = 1e-15) -> float:
    y, p = _paired_arrays(actual, probability)
    if ((y < 0) | (y > 1)).any() or ((p < 0) | (p > 1)).any():
        raise ValueError("Log loss inputs must be probabilities in [0, 1].")
    if not np.isfinite(eps) or eps <= 0 or eps >= 0.5:
        raise ValueError("eps must be finite and between 0 and 0.5.")
    p = np.clip(p, eps, 1 - eps)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))
