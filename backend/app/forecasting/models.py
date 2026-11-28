"""Forecasting models for daily demand.

All models share the interface ``fit(y) -> self`` and ``predict(h) -> ndarray``
where ``y`` is a 1-D array of consecutive daily demand (zero days included)
and the forecast covers the ``h`` days immediately after the last observation.

Leakage control: ``fit`` only sees the training array. Machine-learning
models build features with ``features.make_features`` which uses strictly
past values (shift >= 1), and forecast recursively, feeding their own
predictions back as lags for multi-step horizons.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor

from .features import FEATURE_NAMES, feature_row, make_training_matrix


class Forecaster:
    name: str = "base"
    label: str = "Base"
    description: str = ""

    def fit(self, y: np.ndarray, start_dow: int = 0, start_doy: int = 0) -> Forecaster:  # pragma: no cover
        raise NotImplementedError

    def predict(self, h: int) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError


class NaiveForecaster(Forecaster):
    name, label = "naive", "Naive"
    description = "Repeats the last observed value: ŷ(t+k) = y(t)."

    def fit(self, y, start_dow=0, start_doy=0):
        self.last = float(y[-1]) if len(y) else 0.0
        return self

    def predict(self, h):
        return np.full(h, self.last)


class SeasonalNaiveForecaster(Forecaster):
    name, label = "seasonal_naive", "Seasonal naive (7-day)"
    description = "Repeats the value from the same weekday last week: ŷ(t+k) = y(t+k-7)."

    def __init__(self, season: int = 7):
        self.season = season

    def fit(self, y, start_dow=0, start_doy=0):
        if len(y) >= self.season:
            self.pattern = np.asarray(y[-self.season:], dtype=float)
        else:
            self.pattern = np.full(self.season, float(np.mean(y)) if len(y) else 0.0)
        return self

    def predict(self, h):
        return np.resize(self.pattern, h).astype(float)


class MovingAverageForecaster(Forecaster):
    name, label = "moving_average", "Moving average (28-day)"
    description = "Mean of the last 28 days, held flat over the horizon."

    def __init__(self, window: int = 28):
        self.window = window

    def fit(self, y, start_dow=0, start_doy=0):
        tail = y[-self.window:] if len(y) else np.array([0.0])
        self.level = float(np.mean(tail))
        return self

    def predict(self, h):
        return np.full(h, self.level)


class ExponentialSmoothingForecaster(Forecaster):
    name, label = "ses", "Exponential smoothing (SES)"
    description = ("Simple exponential smoothing ℓ(t) = αy(t) + (1-α)ℓ(t-1); α chosen by "
                   "minimising in-sample one-step squared error on (0.01, 0.99).")

    def fit(self, y, start_dow=0, start_doy=0):
        y = np.asarray(y, dtype=float)
        if len(y) < 3:
            self.alpha, self.level = 0.3, float(np.mean(y)) if len(y) else 0.0
            return self

        def sse(a: float) -> float:
            lvl = y[0]
            err = 0.0
            for v in y[1:]:
                err += (v - lvl) ** 2
                lvl = a * v + (1 - a) * lvl
            return err

        res = minimize_scalar(sse, bounds=(0.01, 0.99), method="bounded")
        self.alpha = float(res.x)
        lvl = y[0]
        for v in y[1:]:
            lvl = self.alpha * v + (1 - self.alpha) * lvl
        self.level = float(lvl)
        return self

    def predict(self, h):
        return np.full(h, self.level)


class CrostonSBAForecaster(Forecaster):
    name, label = "croston_sba", "Croston (SBA) – intermittent"
    description = ("Croston's method with the Syntetos–Boylan bias correction: separate SES of "
                   "non-zero demand size and inter-demand interval, ŷ = (1-α/2)·z/p, α = 0.1.")

    def __init__(self, alpha: float = 0.1):
        self.alpha = alpha

    def fit(self, y, start_dow=0, start_doy=0):
        y = np.asarray(y, dtype=float)
        nz = np.flatnonzero(y > 0)
        if len(nz) == 0:
            self.rate = 0.0
            return self
        z = y[nz[0]]
        p = float(nz[0] + 1)
        q = 1
        for v in y[nz[0] + 1:]:
            if v > 0:
                z = self.alpha * v + (1 - self.alpha) * z
                p = self.alpha * q + (1 - self.alpha) * p
                q = 1
            else:
                q += 1
        self.rate = float((1 - self.alpha / 2) * z / p)
        return self

    def predict(self, h):
        return np.full(h, self.rate)


class _RecursiveMLForecaster(Forecaster):
    """Shared recursive multi-step logic for tree models."""

    min_train = 60

    def _make_model(self):  # pragma: no cover
        raise NotImplementedError

    def fit(self, y, start_dow=0, start_doy=0):
        self.history = np.asarray(y, dtype=float).copy()
        self.start_dow, self.start_doy = start_dow, start_doy
        self.fallback = None
        X, target = make_training_matrix(self.history, start_dow, start_doy)
        if len(target) < self.min_train or np.all(target == target[0]):
            # Not enough signal to learn: fall back to a 28-day moving average.
            self.fallback = MovingAverageForecaster().fit(self.history)
            return self
        self.model = self._make_model()
        self.model.fit(X, target)
        return self

    def predict(self, h):
        if self.fallback is not None:
            return self.fallback.predict(h)
        hist = list(self.history)
        out = np.empty(h)
        for k in range(h):
            t = len(hist)  # index of the day being forecast
            row = feature_row(np.asarray(hist), t, self.start_dow, self.start_doy)
            pred = max(0.0, float(self.model.predict(row.reshape(1, -1))[0]))
            out[k] = pred
            hist.append(pred)
        return out


class RandomForestForecaster(_RecursiveMLForecaster):
    name, label = "random_forest", "Random forest"
    description = ("Random forest regression on lag (1, 7, 14, 28), rolling mean/std (7, 28), "
                   "trend, day-of-week and month features; recursive multi-step forecasting.")

    def __init__(self, n_estimators: int = 80, seed: int = 42):
        self.n_estimators, self.seed = n_estimators, seed

    def _make_model(self):
        return RandomForestRegressor(n_estimators=self.n_estimators, max_depth=10,
                                     min_samples_leaf=3, random_state=self.seed, n_jobs=1)


class GradientBoostingForecaster(_RecursiveMLForecaster):
    name, label = "gradient_boosting", "Gradient boosting"
    description = ("scikit-learn HistGradientBoostingRegressor (squared error) on the same "
                   "leakage-safe features; recursive multi-step forecasting.")

    def __init__(self, seed: int = 42):
        self.seed = seed

    def _make_model(self):
        return HistGradientBoostingRegressor(max_iter=150, learning_rate=0.05, max_depth=4,
                                             min_samples_leaf=10, l2_regularization=1.0,
                                             random_state=self.seed)


MODEL_REGISTRY: dict[str, type[Forecaster]] = {
    cls.name: cls
    for cls in (NaiveForecaster, SeasonalNaiveForecaster, MovingAverageForecaster,
                ExponentialSmoothingForecaster, CrostonSBAForecaster, RandomForestForecaster,
                GradientBoostingForecaster)
}

FAST_MODELS = ["naive", "seasonal_naive", "moving_average", "ses", "croston_sba"]
ML_MODELS = ["random_forest", "gradient_boosting"]


def make_model(name: str, seed: int = 42) -> Forecaster:
    if name not in MODEL_REGISTRY:
        raise ValueError(f"Unknown model '{name}'. Available: {sorted(MODEL_REGISTRY)}")
    cls = MODEL_REGISTRY[name]
    if name in ML_MODELS:
        return cls(seed=seed)
    return cls()


def model_catalog() -> list[dict]:
    return [{"name": c.name, "label": c.label, "description": c.description,
             "family": "machine_learning" if c.name in ML_MODELS else "statistical",
             "features": FEATURE_NAMES if c.name in ML_MODELS else []}
            for c in MODEL_REGISTRY.values()]
