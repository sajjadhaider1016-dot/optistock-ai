"""Forecast evaluation: metrics, rolling-origin backtests, empirical intervals.

Metrics
-------
MAE  = mean |y - ŷ|
RMSE = sqrt(mean (y - ŷ)^2)
WAPE = Σ|y - ŷ| / Σ|y|                  (undefined → None when Σ|y| = 0)
Bias = Σ(ŷ - y) / Σ|y|                  (positive = over-forecast)
MASE = MAE / MAE_in-sample(seasonal naive, m)   (Hyndman & Koehler 2006)

MAPE is intentionally not reported: it is undefined on zero-demand days,
which are common in retail SKU-level data.

Prediction intervals
--------------------
Intervals are *empirical residual quantiles* from rolling-origin backtests
(a split-conformal-style construction): for each horizon step k we pool
the errors e = y - ŷ observed at step k across calibration folds and use
the (α/2, 1-α/2) quantiles. Coverage is then measured on a held-out final
fold that was not used to build the quantiles. With few folds the step-wise
quantiles are noisy, so errors are pooled across steps in blocks.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .models import make_model


def _safe(v: float | None) -> float | None:
    if v is None or not math.isfinite(v):
        return None
    return float(v)


def metrics(y: np.ndarray, yhat: np.ndarray, y_train: np.ndarray | None = None,
            season: int = 7) -> dict[str, float | None]:
    y = np.asarray(y, float)
    yhat = np.asarray(yhat, float)
    e = y - yhat
    denom = np.abs(y).sum()
    mae = float(np.mean(np.abs(e))) if len(e) else None
    out = {
        "mae": mae,
        "rmse": float(np.sqrt(np.mean(e ** 2))) if len(e) else None,
        "wape": float(np.abs(e).sum() / denom) if denom > 0 else None,
        "bias": float((yhat - y).sum() / denom) if denom > 0 else None,
        "mase": None,
    }
    if y_train is not None and len(y_train) > season and mae is not None:
        scale = np.mean(np.abs(y_train[season:] - y_train[:-season]))
        if scale > 0:
            out["mase"] = float(mae / scale)
    return {k: _safe(v) for k, v in out.items()}


@dataclass
class FoldResult:
    origin: int
    train_size: int
    actual: list[float]
    forecast: list[float]
    metrics: dict


@dataclass
class BacktestResult:
    model: str
    horizon: int
    folds: list[FoldResult]
    aggregate: dict
    residuals_by_step: list[list[float]] = field(default_factory=list)


def rolling_origin_backtest(y: np.ndarray, model_name: str, horizon: int, n_folds: int = 4,
                            start_dow: int = 0, start_doy: int = 0, min_train: int = 90,
                            seed: int = 42) -> BacktestResult:
    """Expanding-window evaluation. Fold origins are placed at
    n - horizon * (n_folds - i) for i = 0..n_folds-1 so the last fold ends
    at the last observation. Training data for each fold is y[:origin]."""
    y = np.asarray(y, float)
    n = len(y)
    origins = [n - horizon * (n_folds - i) for i in range(n_folds)]
    origins = [o for o in origins if o >= min_train]
    if not origins:
        raise ValueError(f"Not enough history: need ≥ {min_train + horizon} days, have {n}.")
    folds: list[FoldResult] = []
    res_by_step: list[list[float]] = [[] for _ in range(horizon)]
    all_y, all_f = [], []
    for o in origins:
        train, test = y[:o], y[o:o + horizon]
        m = make_model(model_name, seed=seed).fit(train, start_dow=start_dow,
                                                  start_doy=start_doy)
        f = m.predict(len(test))
        folds.append(FoldResult(o, len(train), test.tolist(), f.tolist(),
                                metrics(test, f, train)))
        for k, (a, p) in enumerate(zip(test, f)):
            res_by_step[k].append(float(a - p))
        all_y.append(test)
        all_f.append(f)
    yy, ff = np.concatenate(all_y), np.concatenate(all_f)
    agg = metrics(yy, ff, y[:origins[0]])
    agg["n_folds"] = len(folds)
    agg["n_points"] = int(len(yy))
    return BacktestResult(model_name, horizon, folds, agg, res_by_step)


def _block_quantiles(residuals_by_step: list[list[float]], alpha: float,
                     block: int = 7) -> tuple[np.ndarray, np.ndarray]:
    h = len(residuals_by_step)
    lo, hi = np.zeros(h), np.zeros(h)
    for start in range(0, h, block):
        pooled = [r for k in range(start, min(h, start + block)) for r in residuals_by_step[k]]
        if not pooled:
            continue
        ql, qh = np.quantile(pooled, [alpha / 2, 1 - alpha / 2])
        lo[start:start + block] = ql
        hi[start:start + block] = qh
    return lo, hi


def empirical_interval(point: np.ndarray, residuals_by_step: list[list[float]],
                       alpha: float = 0.2) -> tuple[np.ndarray, np.ndarray]:
    lo_q, hi_q = _block_quantiles(residuals_by_step, alpha)
    h = len(point)
    lo_q, hi_q = np.resize(lo_q, h), np.resize(hi_q, h)
    return np.maximum(point + lo_q, 0.0), np.maximum(point + hi_q, 0.0)


def interval_calibration(bt: BacktestResult, alpha: float = 0.2) -> dict:
    """Leave-last-fold-out coverage check: quantiles from folds[:-1],
    coverage on folds[-1]."""
    if len(bt.folds) < 3:
        return {"nominal": 1 - alpha, "empirical": None,
                "note": "Fewer than 3 folds: calibration not assessed."}
    calib = [[] for _ in range(bt.horizon)]
    for f in bt.folds[:-1]:
        for k, (a, p) in enumerate(zip(f.actual, f.forecast)):
            calib[k].append(a - p)
    last = bt.folds[-1]
    lo, hi = empirical_interval(np.asarray(last.forecast), calib, alpha)
    a = np.asarray(last.actual)
    cover = float(np.mean((a >= lo) & (a <= hi)))
    return {"nominal": 1 - alpha, "empirical": cover, "n_eval_points": int(len(a)),
            "method": "empirical residual quantiles from earlier folds, evaluated on last fold"}
