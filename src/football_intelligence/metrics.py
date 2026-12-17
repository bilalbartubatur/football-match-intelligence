import numpy as np


def mae(actual, predicted) -> float:
    return float(np.mean(np.abs(np.asarray(actual) - np.asarray(predicted))))


def rmse(actual, predicted) -> float:
    return float(np.sqrt(np.mean((np.asarray(actual) - np.asarray(predicted)) ** 2)))


def brier_score(actual, probability) -> float:
    return float(np.mean((np.asarray(probability) - np.asarray(actual)) ** 2))


def log_loss(actual, probability, eps: float = 1e-15) -> float:
    p = np.clip(np.asarray(probability, dtype=float), eps, 1 - eps)
    y = np.asarray(actual, dtype=float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))
