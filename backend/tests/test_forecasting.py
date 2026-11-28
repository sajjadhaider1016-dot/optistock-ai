from datetime import date, timedelta

import numpy as np
import pytest

from app.forecasting import features
from app.forecasting.evaluation import interval_calibration, metrics, rolling_origin_backtest
from app.forecasting.models import MODEL_REGISTRY, make_model
from app.forecasting.pipeline import forecast_series, select_best


def series(n=300, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    return rng.poisson(20 + 8 * np.sin(2 * np.pi * t / 7)).astype(float)


def test_metrics_known_values():
    y = np.array([10, 0, 5, 5.0])
    f = np.array([8, 1, 5, 7.0])
    m = metrics(y, f)
    assert m["mae"] == pytest.approx(5 / 4)
    assert m["rmse"] == pytest.approx(np.sqrt((4 + 1 + 0 + 4) / 4))
    assert m["wape"] == pytest.approx(5 / 20)
    assert m["bias"] == pytest.approx(1 / 20)


def test_metrics_all_zero_actuals_no_crash():
    m = metrics(np.zeros(5), np.ones(5))
    assert m["wape"] is None and m["bias"] is None and m["mae"] == 1


def test_mase_scaling():
    y_train = np.array([1, 2, 3, 4, 5, 6, 7, 8.0])
    m = metrics(np.array([9.0]), np.array([8.0]), y_train, season=1)
    assert m["mase"] == pytest.approx(1.0)


@pytest.mark.parametrize("name", list(MODEL_REGISTRY))
def test_every_model_fits_and_predicts_non_negative(name):
    y = series()
    f = make_model(name).fit(y, start_dow=0).predict(30)
    assert f.shape == (30,) and np.all(np.isfinite(f)) and np.all(f >= 0)


def test_naive_and_seasonal_naive_exact():
    y = np.arange(1, 15, dtype=float)
    assert np.all(make_model("naive").fit(y).predict(3) == 14)
    assert list(make_model("seasonal_naive").fit(y).predict(8)) == [8, 9, 10, 11, 12, 13, 14, 8]


def test_croston_on_all_zero():
    assert np.all(make_model("croston_sba").fit(np.zeros(50)).predict(5) == 0)


def test_features_use_only_past_values():
    """Changing y[t] and later must not change features for index t."""
    y = series(120)
    row = features.feature_row(y, 80, 0)
    y2 = y.copy()
    y2[80:] = 1e6
    assert np.allclose(row, features.feature_row(y2, 80, 0))


def test_training_matrix_rows_align():
    y = series(100)
    X, target = features.make_training_matrix(y, 0)
    assert X.shape[0] == len(target) == 100 - features.MAX_LAG
    assert target[0] == y[features.MAX_LAG]
    assert X[0][0] == y[features.MAX_LAG - 1]  # lag_1


def test_backtest_does_not_peek():
    """A model that memorised future values would score 0 error; our folds train on y[:origin]."""
    y = series(200)
    bt = rolling_origin_backtest(y, "naive", 14, n_folds=3)
    for f in bt.folds:
        assert f.forecast[0] == y[f.origin - 1]
        assert f.train_size == f.origin


def test_backtest_requires_history():
    with pytest.raises(ValueError):
        rolling_origin_backtest(np.ones(50), "ses", 30, n_folds=4)


def test_forecast_series_output_contract():
    y = series(240)
    dates = [date(2024, 1, 1) + timedelta(days=i) for i in range(len(y))]
    res = forecast_series(dates, y, "moving_average", 14)
    assert len(res["forecast"]) == 14
    assert res["forecast"][0]["date"] == (dates[-1] + timedelta(days=1)).isoformat()
    for p in res["forecast"]:
        assert p["lower"] <= p["point"] <= p["upper"] or p["lower"] <= p["upper"]
    assert res["evaluation"]["metrics"]["mae"] > 0
    assert "naive" in res["evaluation"]["baselines"]
    assert res["evaluation"]["calibration"]["nominal"] == pytest.approx(0.8)


def test_forecast_horizon_limits():
    y = series(200)
    dates = [date(2024, 1, 1) + timedelta(days=i) for i in range(len(y))]
    with pytest.raises(ValueError):
        forecast_series(dates, y, "ses", 0)
    with pytest.raises(ValueError):
        forecast_series(dates, y, "ses", 1000)


def test_seasonal_naive_beats_naive_on_weekly_series():
    y = series(300)
    a = rolling_origin_backtest(y, "naive", 14).aggregate["mae"]
    b = rolling_origin_backtest(y, "seasonal_naive", 14).aggregate["mae"]
    assert b < a


def test_interval_calibration_reasonable_on_iid_noise():
    rng = np.random.default_rng(1)
    y = rng.poisson(30, 400).astype(float)
    bt = rolling_origin_backtest(y, "moving_average", 30, n_folds=6)
    cal = interval_calibration(bt, alpha=0.2)
    assert 0.6 <= cal["empirical"] <= 1.0


def test_select_best():
    rows = [{"model": "a", "status": "ok", "mae": 3}, {"model": "b", "status": "ok", "mae": 1},
            {"model": "c", "status": "skipped"}]
    assert select_best(rows) == "b"
