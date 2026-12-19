import pytest

from football_intelligence.metrics import brier_score, log_loss, mae, rmse


def test_error_metrics():
    assert mae([1, 3], [2, 2]) == 1.0
    assert rmse([1, 3], [2, 2]) == 1.0


def test_probability_metrics():
    assert brier_score([1, 0], [0.8, 0.2]) == pytest.approx(0.04)
    assert log_loss([1, 0], [0.8, 0.2]) > 0
