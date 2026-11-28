"""Leakage-safe time-series features.

For the day at index ``t`` every feature is computed from ``y[:t]`` only
(i.e. values strictly before ``t``). Calendar features (weekday, month) are
known in advance and therefore not leakage.
"""

from __future__ import annotations

import numpy as np

LAGS = (1, 7, 14, 28)
MAX_LAG = 28
FEATURE_NAMES = ([f"lag_{k}" for k in LAGS]
                 + ["roll_mean_7", "roll_std_7", "roll_mean_28", "roll_std_28",
                    "trend_7_vs_28", "dow_sin", "dow_cos", "month_sin", "month_cos"])


def feature_row(y: np.ndarray, t: int, start_dow: int, start_doy: int = 0) -> np.ndarray:
    """Features for target index ``t`` using only ``y[:t]``.

    ``start_dow`` is the weekday (0=Mon) and ``start_doy`` the day-of-year
    (0-based) of ``y[0]``; annual seasonality is encoded smoothly as sin/cos
    of the year phase.
    """
    past = y[:t]
    feats = [past[t - k] if t - k >= 0 else 0.0 for k in LAGS]
    w7 = past[max(0, t - 7):t]
    w28 = past[max(0, t - 28):t]
    m7 = float(w7.mean()) if len(w7) else 0.0
    m28 = float(w28.mean()) if len(w28) else 0.0
    feats += [m7, float(w7.std()) if len(w7) > 1 else 0.0,
              m28, float(w28.std()) if len(w28) > 1 else 0.0,
              m7 - m28]
    dow = (start_dow + t) % 7
    month_phase = ((start_doy + t) % 365.25) / 365.25
    feats += [np.sin(2 * np.pi * dow / 7), np.cos(2 * np.pi * dow / 7),
              np.sin(2 * np.pi * month_phase), np.cos(2 * np.pi * month_phase)]
    return np.asarray(feats, dtype=float)


def make_training_matrix(y: np.ndarray, start_dow: int, start_doy: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Rows for every t in [MAX_LAG, len(y)) — each row only uses y[:t]."""
    n = len(y)
    if n <= MAX_LAG:
        return np.empty((0, len(FEATURE_NAMES))), np.empty(0)
    X = np.vstack([feature_row(y, t, start_dow, start_doy) for t in range(MAX_LAG, n)])
    return X, y[MAX_LAG:].astype(float)
