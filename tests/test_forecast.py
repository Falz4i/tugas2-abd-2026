from datetime import timedelta

import numpy as np
import pytest

from src import forecast as f


def test_features_use_past_calendar_days_only():
    series = {f.TEST - timedelta(days=i): i for i in range(1, 29)}
    before = f.features(series, f.TEST)
    assert before[:9] == [7, 17.5, 1, 2, 14, 21, 28, 4, 14.5]
    series[f.TEST] = 9999
    series[f.TEST + timedelta(days=1)] = 10000
    assert before == f.features(series, f.TEST)


def test_gap_is_not_zero_or_previous_available_row():
    series = {f.START + timedelta(days=i): 10 for i in range(60) if i != 29}
    dates, _, _ = f.samples(series)
    assert [(day - f.START).days for day in dates] == [28, 58, 59]


def test_metrics():
    assert f.scores([5, 9], [2, 13]) == pytest.approx((3.5, np.sqrt(12.5)))


def test_validation_selection_locked_before_test(monkeypatch):
    first = f.VALID - timedelta(days=30)
    series = {first + timedelta(days=i): 11 for i in range((f.END - first).days + 2)}
    series[f.TEST] = 100
    calls = []

    def mock_predict(x, y, future):
        calls.append(len(y))
        assert max(y) == 11
        ridge, forest = (11, 10) if len(calls) == 1 else (10, 11)
        return {m: np.full(len(future), v, dtype=float)
                for m, v in zip(f.MODELS, (1, 2, ridge, forest), strict=True)}

    monkeypatch.setattr(f, "predict", mock_predict)
    frame = f.evaluate("Tempo", series)
    assert calls == [2, 367]
    assert frame.height == 516
    assert frame["day"][0] == f.VALID
    assert frame["day"][-1] == f.END
    assert frame["selected_model"].unique().to_list() == ["ridge"]
    assert frame["prediction"][-1] == 10
    assert frame["error"][-1] == -1


def test_real_estimators_and_baselines():
    x = np.arange(480, dtype=float).reshape(30, 16)
    y = np.arange(30)
    result = f.predict(x, y, x[:2])
    assert set(result) == set(f.MODELS)
    assert np.array_equal(result[f.BASE], x[:2, 0])
    assert np.array_equal(result["weekly_mean"], x[:2, 1])
    for values in result.values():
        assert np.isfinite(values).all() and (values >= 0).all()
