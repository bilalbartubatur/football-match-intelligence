from football_intelligence.metrics import mae, rmse


def test_error_metrics():
    assert mae([1, 3], [2, 2]) == 1.0
    assert rmse([1, 3], [2, 2]) == 1.0
