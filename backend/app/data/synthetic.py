"""Synthetic demand scenarios for robustness experiments and offline demos.

Everything produced here is SYNTHETIC and labelled as such wherever it is
displayed. Generators are seeded for reproducibility.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

SCENARIOS = {
    "stable": "Poisson demand, constant mean 20/day",
    "seasonal": "Mean 20/day with ±40% weekly and ±30% annual seasonality",
    "trending": "Mean rising linearly from 10 to 35/day over the period",
    "intermittent": "Demand on ~25% of days, size ~ 1+Poisson(4) (Croston-type)",
    "spikes": "Mean 15/day with random 4–8× promotional spikes on ~3% of days",
    "regime_shift": "Mean 15/day, jumps permanently to 30/day at 70% of the period",
}


def generate(scenario: str, days: int = 730, seed: int = 0, start: date = date(2023, 1, 2)) -> pd.DataFrame:
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario {scenario}. Options: {list(SCENARIOS)}")
    rng = np.random.default_rng(seed)
    t = np.arange(days)
    if scenario == "stable":
        lam = np.full(days, 20.0)
        y = rng.poisson(lam)
    elif scenario == "seasonal":
        dates = [start + timedelta(days=int(i)) for i in t]
        dow = np.array([d.weekday() for d in dates])
        weekly = 1 + 0.4 * np.cos(2 * np.pi * (dow - 4) / 7)
        annual = 1 + 0.3 * np.sin(2 * np.pi * t / 365.25)
        y = rng.poisson(20 * weekly * annual)
    elif scenario == "trending":
        y = rng.poisson(np.linspace(10, 35, days))
    elif scenario == "intermittent":
        occur = rng.random(days) < 0.25
        y = np.where(occur, 1 + rng.poisson(4, days), 0)
    elif scenario == "spikes":
        base = rng.poisson(15, days).astype(float)
        spike = rng.random(days) < 0.03
        y = np.where(spike, base * rng.uniform(4, 8, days), base).round()
    else:  # regime_shift
        lam = np.where(t < int(0.7 * days), 15.0, 30.0)
        y = rng.poisson(lam)
    return pd.DataFrame({"date": pd.date_range(start, periods=days, freq="D"),
                         "quantity": y.astype(float)})


def synthetic_transactions(n_products: int = 12, days: int = 730, seed: int = 7) -> pd.DataFrame:
    """A small synthetic transaction file (CSV-like) for the upload demo."""
    rng = np.random.default_rng(seed)
    names = list(SCENARIOS)
    rows = []
    for i in range(n_products):
        sc = names[i % len(names)]
        d = generate(sc, days, seed=seed + i)
        price = round(float(rng.uniform(1.5, 25)), 2)
        for dt, q in zip(d["date"], d["quantity"]):
            if q > 0:
                rows.append({"InvoiceNo": f"S{len(rows):07d}", "StockCode": f"SYN{i:03d}",
                             "Description": f"Synthetic item {i:03d} ({sc})", "Quantity": int(q),
                             "InvoiceDate": dt.strftime("%Y-%m-%d"), "UnitPrice": price})
    return pd.DataFrame(rows)
