"""High-level forecasting workflow used by the API and experiments."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from .evaluation import empirical_interval, interval_calibration, rolling_origin_backtest
from .models import FAST_MODELS, ML_MODELS, MODEL_REGISTRY, make_model

MAX_HORIZON = 180


def calendar_offsets(first_day: date) -> tuple[int, int]:
    return first_day.weekday(), first_day.timetuple().tm_yday - 1


def demand_warnings(y: np.ndarray) -> list[str]:
    w: list[str] = []
    n = len(y)
    if n < 120:
        w.append(f"Only {n} days of history; ML models need ≥ 120 days to be evaluated reliably.")
    zero_share = float(np.mean(y == 0)) if n else 1.0
    if zero_share > 0.5:
        w.append(f"Intermittent demand: {zero_share:.0%} zero-demand days. Point forecasts of "
                 "the mean rate are not daily predictions; prefer Croston/SBA and judge by "
                 "simulated service level.")
    if n and np.sum(y) == 0:
        w.append("No demand recorded in history.")
    if n >= 56:
        recent, prior = y[-28:].mean(), y[-56:-28].mean()
        if prior > 0 and recent / prior > 2.5:
            w.append("Recent 28-day demand is more than 2.5× the previous 28 days (possible "
                     "spike or regime change).")
    return w


def compare_models(y: np.ndarray, first_day: date, horizon: int, models: list[str] | None = None,
                   n_folds: int = 4, seed: int = 42) -> list[dict]:
    dow, doy = calendar_offsets(first_day)
    models = models or (FAST_MODELS + ML_MODELS)
    rows = []
    for name in models:
        try:
            bt = rolling_origin_backtest(y, name, horizon, n_folds=n_folds, start_dow=dow,
                                         start_doy=doy, seed=seed)
            rows.append({"model": name, "label": MODEL_REGISTRY[name].label, **bt.aggregate,
                         "status": "ok"})
        except ValueError as exc:
            rows.append({"model": name, "label": MODEL_REGISTRY[name].label, "status": "skipped",
                         "reason": str(exc)})
    return rows


def select_best(rows: list[dict], key: str = "mae") -> str:
    ok = [r for r in rows if r.get("status") == "ok" and r.get(key) is not None]
    if not ok:
        return "moving_average"
    return min(ok, key=lambda r: r[key])["model"]


def forecast_series(dates: list[date], y: np.ndarray, model: str, horizon: int,
                    n_folds: int = 4, interval_level: float = 0.8, seed: int = 42) -> dict:
    """Fit on full history, forecast ``horizon`` days, evaluate by rolling origin.

    If ``model == "auto"`` every model is backtested and the lowest-MAE
    model is chosen (selection uses the backtest folds; reported metrics for
    the chosen model are therefore optimistic — this is disclosed).
    """
    if not (1 <= horizon <= MAX_HORIZON):
        raise ValueError(f"Horizon must be between 1 and {MAX_HORIZON} days.")
    y = np.asarray(y, float)
    if len(y) == 0:
        raise ValueError("Empty demand series.")
    dow, doy = calendar_offsets(dates[0])
    warnings = demand_warnings(y)
    comparison = None
    if model == "auto":
        comparison = compare_models(y, dates[0], horizon, n_folds=n_folds, seed=seed)
        model = select_best(comparison)
        warnings.append("Model chosen automatically by lowest backtest MAE; its reported "
                        "metrics are selection-biased (optimistic).")
    alpha = 1 - interval_level
    bt = None
    try:
        bt = rolling_origin_backtest(y, model, horizon, n_folds=n_folds, start_dow=dow,
                                     start_doy=doy, seed=seed)
    except ValueError as exc:
        warnings.append(f"Backtest not possible: {exc}")
    fitted = make_model(model, seed=seed).fit(y, start_dow=dow, start_doy=doy)
    point = np.maximum(fitted.predict(horizon), 0.0)
    lower = upper = None
    calibration = None
    if bt is not None:
        lo, hi = empirical_interval(point, bt.residuals_by_step, alpha)
        lower, upper = lo.tolist(), hi.tolist()
        calibration = interval_calibration(bt, alpha)
    # Baseline comparison on the same folds
    baselines = {}
    if bt is not None:
        for b in ("naive", "seasonal_naive"):
            if b == model:
                continue
            bb = rolling_origin_backtest(y, b, horizon, n_folds=n_folds, start_dow=dow,
                                         start_doy=doy, seed=seed)
            baselines[b] = bb.aggregate
    last = dates[-1]
    fdates = [(last + timedelta(days=k + 1)).isoformat() for k in range(horizon)]
    backtest_points = []
    if bt is not None:
        for f in bt.folds:
            for k, (a, p) in enumerate(zip(f.actual, f.forecast)):
                backtest_points.append({"date": (dates[0] + timedelta(days=f.origin + k)).isoformat(),
                                        "actual": a, "forecast": p, "fold_origin": f.origin})
    return {
        "model": model,
        "model_label": MODEL_REGISTRY[model].label,
        "model_description": MODEL_REGISTRY[model].description,
        "horizon": horizon,
        "interval_level": interval_level,
        "interval_method": ("Empirical residual quantiles from rolling-origin backtest errors, "
                            "pooled in 7-day horizon blocks; clipped at 0."),
        "training_period": {"start": dates[0].isoformat(), "end": last.isoformat(), "days": len(y)},
        "evaluation": None if bt is None else {
            "scheme": f"expanding window, {len(bt.folds)} folds × {horizon} days",
            "start": backtest_points[0]["date"] if backtest_points else None,
            "end": backtest_points[-1]["date"] if backtest_points else None,
            "metrics": bt.aggregate,
            "baselines": baselines,
            "calibration": calibration,
            "error_distribution": [p["actual"] - p["forecast"] for p in backtest_points],
        },
        "backtest": backtest_points,
        "forecast": [{"date": d, "point": float(p),
                      "lower": None if lower is None else float(lower[i]),
                      "upper": None if upper is None else float(upper[i])}
                     for i, (d, p) in enumerate(zip(fdates, point))],
        "comparison": comparison,
        "warnings": warnings,
    }


def series_from_frame(df: pd.DataFrame) -> tuple[list[date], np.ndarray]:
    """df with columns date, quantity (already complete daily calendar)."""
    df = df.sort_values("date")
    return [pd.Timestamp(d).date() for d in df["date"]], df["quantity"].to_numpy(float)

