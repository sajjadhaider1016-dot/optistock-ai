"""Reproducible OptiStock AI benchmark.

Runs on the processed UCI Online Retail subset (real sales) plus seeded
synthetic scenarios, and writes a single JSON (and CSVs) to
research/experiments/. The web app, the notebook and the PDF report all read
these files — no result is typed in by hand.

    python scripts/run_benchmark.py                 # full run (~10 min)
    python scripts/run_benchmark.py --quick         # 10 products, fast models only
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import scipy  # noqa: E402
import sklearn  # noqa: E402
from scipy.stats import spearmanr, wilcoxon  # noqa: E402

from app.data.synthetic import SCENARIOS, generate  # noqa: E402
from app.forecasting.evaluation import metrics, rolling_origin_backtest  # noqa: E402
from app.forecasting.models import FAST_MODELS, ML_MODELS, MODEL_REGISTRY  # noqa: E402
from app.inventory import formulas as F  # noqa: E402
from app.simulation.engine import SimConfig, compare_policies  # noqa: E402

DATA = ROOT / "datasets" / "processed"
OUT = ROOT / "research" / "experiments"

COSTS = {"unit_cost": "0.6 × median selling price", "holding_cost_annual": "25% of unit cost",
         "shortage_cost": "0.4 × median selling price (lost gross margin)",
         "ordering_cost": "£25 per order", "lead_time": "7 days, σ = 2 days (sampled, shared by all policies)",
         "service_level": "95% cycle service level target", "unmet_demand": "lost sales",
         "safety_stock": "empirical block-bootstrap quantile incl. review undershoot (default); "
                         "rows marked |normal use z·σ·√(L) with lead-time variance"}


def load(n_products: int):
    daily = pd.read_csv(DATA / "uci_online_retail_top100_daily.csv", parse_dates=["date"])
    prods = pd.read_csv(DATA / "uci_online_retail_top100_products.csv").head(n_products)
    series = {}
    for sku in prods["sku"].astype(str):
        g = daily[daily["sku"].astype(str) == sku].sort_values("date")
        series[sku] = (g["date"].iloc[0].date(), g["quantity"].to_numpy(float))
    version = hashlib.sha256(daily[["sku", "date", "quantity"]].to_csv(index=False).encode()).hexdigest()[:16]
    return prods, series, version


def forecast_benchmark(prods, series, models, horizon, folds, seed):
    rows = []
    for _, p in prods.iterrows():
        sku = str(p["sku"])
        d0, y = series[sku]
        for m in models:
            bt = rolling_origin_backtest(y, m, horizon, n_folds=folds, start_dow=d0.weekday(),
                                         start_doy=d0.timetuple().tm_yday - 1, seed=seed)
            ys = np.concatenate([f.actual for f in bt.folds])
            fs = np.concatenate([f.forecast for f in bt.folds])
            rows.append({"sku": sku, "demand_class": p["demand_class"], "model": m,
                         **bt.aggregate, "sum_abs_err": float(np.abs(ys - fs).sum()),
                         "sum_err": float((fs - ys).sum()), "sum_actual": float(ys.sum())})
        print(f"  forecast {sku} done", flush=True)
    df = pd.DataFrame(rows)
    best = df.loc[df.groupby("sku")["mae"].idxmin()]
    wins = best["model"].value_counts().to_dict()
    summary = []
    for m in models:
        g = df[df["model"] == m]
        summary.append({"model": m, "label": MODEL_REGISTRY[m].label,
                        "mae": float(g["mae"].mean()), "rmse": float(g["rmse"].mean()),
                        "wape": float(g["sum_abs_err"].sum() / g["sum_actual"].sum()),
                        "bias": float(g["sum_err"].sum() / g["sum_actual"].sum()),
                        "mase_median": float(g["mase"].median()),
                        "n_products": int(len(g)), "wins": int(wins.get(m, 0))})
    summary.sort(key=lambda r: r["wape"])
    by_class = {}
    for cls, g in df.groupby("demand_class"):
        by_class[cls] = {m: float(gg["sum_abs_err"].sum() / gg["sum_actual"].sum())
                         for m, gg in g.groupby("model")}
    return df, summary, by_class


def product_cfg(p, **over) -> SimConfig:
    price = float(p["unit_price"])
    base = dict(lead_time_days=7, lead_time_std_days=2.0, service_level=0.95, ordering_cost=25.0,
                holding_cost_annual=0.25 * 0.6 * price, shortage_cost=0.4 * price,
                unit_cost=0.6 * price, unmet_mode="lost_sales", forecaster="ses", seed=42)
    base.update(over)
    return SimConfig(**base)


def policy_benchmark(prods, series, forecasters, train_frac, seed):
    rows, examples = [], {}
    for _, p in prods.iterrows():
        sku = str(p["sku"])
        d0, y = series[sku]
        split = int(len(y) * train_frac)
        runs = [(fc, "empirical") for fc in forecasters] + [(forecasters[0], "normal")]
        for fc, ssm in runs:
            cfg = product_cfg(p, forecaster=fc, seed=seed, safety_stock_method=ssm)
            comp = compare_policies(y[:split], y[split:], cfg, start_dow=d0.weekday(),
                                    start_doy=d0.timetuple().tm_yday - 1, keep_trajectory=False)
            for r in comp["results"]:
                if r.policy != "forecast_driven" and fc != forecasters[0]:
                    continue  # baseline/traditional do not depend on the forecaster
                if r.policy == "baseline" and ssm == "normal":
                    continue  # baseline has no safety stock
                name = r.policy if r.policy != "forecast_driven" else f"forecast_driven[{fc}]"
                if ssm == "normal" and r.policy != "baseline":
                    name += "|normal"
                rows.append({"sku": sku, "demand_class": p["demand_class"],
                             "zero_share": float(p["zero_share"]), "policy": name,
                             "safety_stock_method": "n/a" if r.policy == "baseline" else ssm, **r.metrics})
        print(f"  policies {sku} done", flush=True)
    return pd.DataFrame(rows)


def summarise_policies(df):
    keys = ["total_cost", "ordering_cost", "holding_cost", "shortage_cost", "average_inventory",
            "stockout_days", "number_of_orders", "unmet_demand"]
    out = []
    for pol, g in df.groupby("policy", sort=False):
        row = {"policy": pol, **{k: float(g[k].sum()) for k in keys}}
        row["fill_rate"] = float(g["fulfilled_demand"].sum() / g["total_demand"].sum())
        row["cycle_service_level"] = float(g["cycle_service_level"].mean())
        row["stockout_days"] = float(g["stockout_days"].mean())
        row["average_inventory"] = float(g["average_inventory"].mean())
        row["n_products"] = int(len(g))
        out.append(row)
    return out


def paired(df, a, b):
    pa = df[df["policy"] == a].set_index("sku")["total_cost"]
    pb = df[df["policy"] == b].set_index("sku")["total_cost"]
    idx = pa.index.intersection(pb.index)
    diff = (pa[idx] - pb[idx]).to_numpy()
    p = float(wilcoxon(diff).pvalue) if np.any(diff != 0) and len(diff) >= 6 else None
    rel = ((pa[idx] - pb[idx]) / pb[idx].replace(0, np.nan)).to_numpy()
    return {"comparison": f"{a} − {b}", "n": int(len(idx)), "wins": int((diff < 0).sum()),
            "median_diff": float(np.median(diff)), "mean_diff": float(np.mean(diff)),
            "median_relative_diff": float(np.nanmedian(rel)), "p_value": p,
            "test": "two-sided Wilcoxon signed-rank on per-product total cost"}


def robustness(seeds, forecaster):
    rows = []
    variants = [(sc, {}) for sc in SCENARIOS] + [
        ("stable", {"lead_time_days": 14, "_variant": "lead time 14 d"}),
        ("stable", {"lead_time_days": 7, "lead_time_std_days": 4.0, "_variant": "lead time σ = 4 d"}),
        ("seasonal", {"lead_time_days": 21, "lead_time_std_days": 5.0, "_variant": "lead time 21 ± 5 d"}),
    ]
    for sc, over in variants:
        variant = over.pop("_variant", "base (L = 7 d)") if over else "base (L = 7 d)"
        agg: dict[str, list] = {}
        for s in range(seeds):
            y = generate(sc, 730, seed=100 + s)["quantity"].to_numpy(float)
            cfg = SimConfig(**{**dict(lead_time_days=7, service_level=0.95, ordering_cost=25,
                                      holding_cost_annual=1.0, shortage_cost=2.0, unit_cost=4.0,
                                      forecaster=forecaster, seed=s), **over})
            comp = compare_policies(y[:365], y[365:], cfg, start_dow=0, keep_trajectory=False)
            for r in comp["results"]:
                agg.setdefault(r.policy, []).append(r.metrics)
        for pol, ms in agg.items():
            rows.append({"scenario": sc, "variant": variant, "policy": pol, "seeds": seeds,
                         "total_cost": float(np.mean([m["total_cost"] for m in ms])),
                         "total_cost_sd": float(np.std([m["total_cost"] for m in ms])),
                         "fill_rate": float(np.mean([m["fill_rate"] for m in ms])),
                         "cycle_service_level": float(np.mean([m["cycle_service_level"] for m in ms])),
                         "stockout_days": float(np.mean([m["stockout_days"] for m in ms])),
                         "average_inventory": float(np.mean([m["average_inventory"] for m in ms]))})
        print(f"  robustness {sc} / {variant} done", flush=True)
    return rows


def service_sweep(prods, series, levels, forecaster, train_frac, seed):
    rows = []
    for sl in levels:
        acc: dict[str, dict] = {}
        for _, p in prods.iterrows():
            d0, y = series[str(p["sku"])]
            split = int(len(y) * train_frac)
            comp = compare_policies(y[:split], y[split:], product_cfg(p, service_level=sl,
                                                                      forecaster=forecaster, seed=seed),
                                    ["traditional", "rolling_traditional", "forecast_driven"],
                                    start_dow=d0.weekday(),
                                    keep_trajectory=False)
            for r in comp["results"]:
                a = acc.setdefault(r.policy, {"cost": 0.0, "ful": 0.0, "dem": 0.0, "inv": 0.0})
                a["cost"] += r.metrics["total_cost"]
                a["ful"] += r.metrics["fulfilled_demand"]
                a["dem"] += r.metrics["total_demand"]
                a["inv"] += r.metrics["average_inventory"] * float(p["unit_price"]) * 0.6
        for pol, a in acc.items():
            rows.append({"service_level": sl, "policy": pol, "total_cost": a["cost"],
                         "fill_rate": a["ful"] / a["dem"], "inventory_investment": a["inv"]})
        print(f"  service level {sl} done", flush=True)
    return rows


def lead_time_safety_stock():
    """Analytic: safety stock vs lead time and lead-time uncertainty (μ=20, σ=8, 95%)."""
    z = F.z_value(0.95)
    return [{"lead_time_days": L, "lead_time_std_days": sL,
             "safety_stock": F.safety_stock(z, 8, L, sL, 20).value}
            for L in (1, 3, 7, 14, 21, 28) for sL in (0, 1, 2, 4)]


def findings(fc_summary, pol_summary, tests, rob, by_class_cost, corr):
    f = []
    best = fc_summary[0]
    naive = next(r for r in fc_summary if r["model"] == "naive")
    winner = max(fc_summary, key=lambda r: r["wins"])
    if best["model"] == "naive":
        f.append(f"No model beat the naive forecast on pooled WAPE ({naive['wape']:.3f}); the most frequent "
                 f"per-product winner (lowest MAE) was {winner['label']} ({winner['wins']} products).")
    else:
        f.append(f"Lowest pooled WAPE: {best['label']} ({best['wape']:.3f}) vs naive {naive['wape']:.3f}; most "
                 f"frequent per-product winner: {winner['label']} ({winner['wins']} products).")
    by = {r["policy"]: r for r in pol_summary}
    for name, r in by.items():
        if name.endswith("|normal") and name[:-7] in by:
            e = by[name[:-7]]
            f.append(f"Safety stock method for {name[:-7]}: mean cycle service level {r['cycle_service_level']:.1%} "
                     f"(normal formula) → {e['cycle_service_level']:.1%} (empirical bootstrap) against a 95% "
                     f"target; fill rate {r['fill_rate']:.1%} → {e['fill_rate']:.1%}; total cost "
                     f"{e['total_cost'] / r['total_cost'] - 1:+.1%}.")
    for name, r in by.items():
        f.append(f"{name}: total cost {r['total_cost']:,.0f}, fill rate {r['fill_rate']:.3f}, "
                 f"mean CSL {r['cycle_service_level']:.3f}, {r['stockout_days']:.1f} stockout days/product.")
    for t in tests:
        sig = "statistically significant (p < 0.05)" if (t["p_value"] is not None and t["p_value"] < 0.05) \
            else "not statistically significant at 5%"
        pv = "n/a" if t["p_value"] is None else f"{t['p_value']:.3g}"
        f.append(f"{t['comparison']}: lower cost on {t['wins']}/{t['n']} products; median Δ "
                 f"{t['median_diff']:,.1f} ({t['median_relative_diff']:+.1%}); {sig} (p = {pv}).")
    worst = []
    for sc in {r["scenario"] + " / " + r["variant"] for r in rob}:
        rs = {r["policy"]: r for r in rob if r["scenario"] + " / " + r["variant"] == sc}
        if "forecast_driven" in rs and "traditional" in rs:
            d = rs["forecast_driven"]["total_cost"] / rs["traditional"]["total_cost"] - 1
            worst.append((d, sc))
    worst.sort()
    if worst:
        f.append("Robustness — forecast-driven vs traditional cost change: best "
                 f"{worst[0][1]} ({worst[0][0]:+.1%}), worst {worst[-1][1]} ({worst[-1][0]:+.1%}).")
    for cls, d in by_class_cost.items():
        f.append(f"Demand class '{cls}': forecast-driven minus traditional median relative cost "
                 f"{d:+.1%}.")
    if corr is not None:
        f.append(f"Spearman correlation between a product's SES WAPE and the relative cost change of "
                 f"forecast-driven vs traditional: ρ = {corr['rho']:.2f} (p = {corr['p']:.3f}, n = {corr['n']}).")
    return f


LIMITATIONS = [
    "Historical sales are treated as true demand; demand lost to stockouts in the original business is unobservable.",
    "Inventory positions, lead times and all cost parameters are assumptions — the UCI data contain none of them. "
    "Costs and savings are therefore simulated, not realised retailer savings.",
    "Only ~374 days of history: annual seasonality cannot be learned (one cycle), and the test period is ~6 months.",
    "Top-selling products only; many SKUs are lumpy/erratic, which violates the normal lead-time-demand assumption "
    "behind safety-stock formulas.",
    "Policy parameters were not tuned per product; the forecast-driven policy uses a fixed refit cadence (7 days).",
    "The evaluation half-year (Jun–Dec 2011) contains the Q4 seasonal ramp-up while the training half does not; "
    "static policies are structurally disadvantaged. The rolling_traditional ablation is included to separate the "
    "benefit of re-estimation from the benefit of the forecasting model.",
    "Prediction intervals are empirical and calibrated on few folds; coverage estimates are noisy.",
    "Single-echelon, single-supplier model; no quantity discounts, perishability or capacity in the simulator.",
]


def refresh_findings(path: Path) -> None:
    """Recompute the findings text of an existing experiment file from its own tables."""
    exp = json.loads(path.read_text(encoding="utf-8"))
    pol = exp["policies"]
    exp["findings"] = findings(exp["forecasting"]["summary"], pol["summary"], pol["paired_tests"],
                               exp["robustness"], pol["relative_cost_by_demand_class"],
                               exp.get("forecast_accuracy_vs_cost"))
    path.write_text(json.dumps(exp, indent=1, default=float), encoding="utf-8")
    print("\n".join(exp["findings"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--products", type=int, default=50)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--id", default=None)
    ap.add_argument("--refresh-findings", default=None, help="path to an experiment JSON")
    args = ap.parse_args()
    if args.refresh_findings:
        refresh_findings(Path(args.refresh_findings))
        return
    t0 = time.time()
    n = 10 if args.quick else args.products
    models = FAST_MODELS if args.quick else FAST_MODELS + ML_MODELS
    forecasters = ["ses"] if args.quick else ["ses", "gradient_boosting"]
    prods, series, version = load(n)
    exp_id = args.id or ("benchmark_" + datetime.now(UTC).strftime("%Y%m%d_%H%M%S") + ("_quick" if args.quick else ""))
    horizon, folds, train_frac = 28, 4, 0.5
    print(f"[{exp_id}] {n} products, models={models}")

    fc_df, fc_summary, fc_by_class = forecast_benchmark(prods, series, models, horizon, folds, args.seed)
    pol_df = policy_benchmark(prods, series, forecasters, train_frac, args.seed)
    pol_summary = summarise_policies(pol_df)
    tests = [paired(pol_df, f"forecast_driven[{fc}]", "traditional") for fc in forecasters]
    f0 = f"forecast_driven[{forecasters[0]}]"
    tests += [paired(pol_df, "traditional", "traditional|normal"),
              paired(pol_df, "rolling_traditional", "rolling_traditional|normal"),
              paired(pol_df, f0, f0 + "|normal"),
              paired(pol_df, f"forecast_driven[{forecasters[0]}]", "rolling_traditional"),
              paired(pol_df, "rolling_traditional", "traditional"),
              paired(pol_df, "traditional", "baseline"),
              paired(pol_df, f"forecast_driven[{forecasters[0]}]", "baseline")]
    # by demand class
    fd = pol_df[pol_df["policy"] == f"forecast_driven[{forecasters[0]}]"].set_index("sku")
    tr = pol_df[pol_df["policy"] == "traditional"].set_index("sku")
    rel = (fd["total_cost"] - tr["total_cost"]) / tr["total_cost"]
    by_class_cost = {cls: float(rel[fd["demand_class"] == cls].median())
                     for cls in fd["demand_class"].unique()}
    by_class_table = []
    for cls in pol_df["demand_class"].unique():
        g = pol_df[pol_df["demand_class"] == cls]
        for r in summarise_policies(g):
            by_class_table.append({"demand_class": cls, **r})
    ses_wape = fc_df[fc_df["model"] == "ses"].set_index("sku")["wape"]
    common = ses_wape.index.intersection(rel.index)
    corr = None
    if len(common) >= 6:
        rho, p = spearmanr(ses_wape[common], rel[common])
        corr = {"rho": float(rho), "p": float(p), "n": int(len(common))}
    failures = (pd.DataFrame({"relative_cost_change": rel, "demand_class": fd["demand_class"],
                              "zero_share": fd["zero_share"], "fd_fill_rate": fd["fill_rate"],
                              "trad_fill_rate": tr["fill_rate"]})
                .sort_values("relative_cost_change", ascending=False).head(8).reset_index())
    desc = prods.set_index(prods["sku"].astype(str))["description"]
    failures["description"] = failures["sku"].map(desc)
    rob = robustness(3 if args.quick else 10, forecasters[0])
    sweep_prods = prods.head(10 if args.quick else 25)
    sweep = service_sweep(sweep_prods, series, [0.80, 0.90, 0.95, 0.975, 0.99], forecasters[0],
                          train_frac, args.seed)
    first = series[str(prods.iloc[0]["sku"])]
    days = len(first[1])
    split = int(days * train_frac)
    d0 = first[0]
    meta = {
        "experiment_id": exp_id, "name": "UCI Online Retail policy & forecasting benchmark", "kind": "benchmark",
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "dataset": "UCI Online Retail (DOI 10.24432/C5BW33), top products by units after cleaning",
        "dataset_version": version, "n_products": n, "seed": args.seed,
        "data_split": (f"forecasting: expanding-window, {folds} folds × {horizon} days ending at last day; "
                       f"simulation: train {d0} + {split} days, test remaining {days - split} days"),
        "forecasting_models": models, "inventory_policies": ["baseline", "traditional", "rolling_traditional"] +
        [f"forecast_driven[{f}]" for f in forecasters],
        "cost_assumptions": COSTS,
        "simulation_assumptions": "daily discrete-time, lost sales, orders placed end of day, arrival after sampled lead time",
        "command": "python scripts/run_benchmark.py" + (" --quick" if args.quick else f" --products {n}"),
        "software": f"python {platform.python_version()}, numpy {np.__version__}, pandas {pd.__version__}, "
                    f"scikit-learn {sklearn.__version__}, scipy {scipy.__version__}",
        "runtime_seconds": None,
    }
    exp = {
        "meta": meta,
        "forecasting": {"design": f"Rolling-origin evaluation: {folds} expanding-window folds, horizon {horizon} days, "
                                  "identical folds for all models. MAE/RMSE averaged over products; WAPE and bias "
                                  "pooled (Σ|e|/Σy); MASE is the median across products (seasonal-naive m = 7 scaling).",
                        "horizon": horizon, "n_folds": folds, "summary": fc_summary,
                        "wape_by_demand_class": fc_by_class,
                        "per_product": fc_df.drop(columns=["sum_abs_err", "sum_err", "sum_actual"]).to_dict("records")},
        "policies": {"design": "Each product simulated over the identical test period with the same demand, initial "
                               "stock (mean × (L + 14)), sampled lead times and costs for every policy. Totals are "
                               "summed over products; fill rate pooled; CSL and stockout days averaged per product.",
                     "summary": pol_summary, "paired_tests": tests, "by_demand_class": by_class_table,
                     "relative_cost_by_demand_class": by_class_cost,
                     "per_product": pol_df.to_dict("records")},
        "forecast_accuracy_vs_cost": corr,
        "robustness": rob,
        "sensitivity": {"service_level": sweep, "service_level_products": int(len(sweep_prods)),
                        "lead_time_safety_stock": lead_time_safety_stock()},
        "failure_cases": failures.to_dict("records"),
        "limitations": LIMITATIONS,
    }
    exp["findings"] = findings(fc_summary, pol_summary, tests, rob, by_class_cost, corr)
    meta["runtime_seconds"] = round(time.time() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{exp_id}.json"
    path.write_text(json.dumps(exp, indent=1, default=float), encoding="utf-8")
    fc_df.to_csv(OUT / f"{exp_id}_fc.csv", index=False)  # short names: Windows MAX_PATH
    pol_df.to_csv(OUT / f"{exp_id}_pol.csv", index=False)
    print(f"Wrote {path} in {meta['runtime_seconds']} s")
    print("\n".join(exp["findings"]))


if __name__ == "__main__":
    main()
