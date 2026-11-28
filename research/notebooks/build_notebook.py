"""Builds reproduce_findings.ipynb (kept as code so the notebook is reviewable)."""
from pathlib import Path

import nbformat as nbf

nb = nbf.v4.new_notebook()
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
nb.cells = [
    md("# OptiStock AI — reproducing the main findings\n\nThis notebook (1) loads the stored benchmark, "
       "(2) **independently recomputes** the headline statistics from the per-product rows, (3) re-runs one "
       "product's simulation from scratch and checks it matches the stored result, and (4) plots the key figures. "
       "Run from the repository root or from `research/notebooks/`."),
    code("import json, sys\nfrom pathlib import Path\nimport numpy as np, pandas as pd\n"
         "from scipy.stats import wilcoxon, spearmanr\n"
         "ROOT = Path.cwd()\nwhile not (ROOT / 'backend').exists():\n    ROOT = ROOT.parent\n"
         "sys.path.insert(0, str(ROOT / 'backend'))\n"
         "EXP = json.loads((ROOT / 'research/experiments/benchmark_uci_top50_v3.json').read_text(encoding='utf-8'))\n"
         "EXP['meta']['experiment_id'], EXP['meta']['dataset_version'], EXP['meta']['seed']"),
    md("## 1. Forecasting benchmark"),
    code("pd.DataFrame(EXP['forecasting']['summary'])[['label','mae','rmse','wape','bias','mase_median','wins']].round(3)"),
    md("## 2. Recompute the paired tests from per-product rows"),
    code("pol = pd.DataFrame(EXP['policies']['per_product'])\n"
         "wide = pol.pivot(index='sku', columns='policy', values='total_cost')\n"
         "def test(a, b):\n    d = wide[a] - wide[b]\n"
         "    return dict(comparison=f'{a} - {b}', wins=int((d < 0).sum()), n=len(d), median_rel=float(np.median(d / wide[b])),\n"
         "                p=float(wilcoxon(d).pvalue))\n"
         "rows = [test('forecast_driven[ses]', 'traditional'), test('forecast_driven[ses]', 'rolling_traditional'),\n"
         "        test('rolling_traditional', 'traditional')]\npd.DataFrame(rows).round(4)"),
    code("stored = {t['comparison'].replace(' − ', ' - '): t for t in EXP['policies']['paired_tests']}\n"
         "for r in rows:\n    s = stored[r['comparison']]\n"
         "    assert s['wins'] == r['wins'] and abs(s['p_value'] - r['p']) < 1e-12, r\n'paired tests match stored values'"),
    md("## 2b. Safety-stock method: normal formula vs distribution-free bootstrap"),
    code("rows = []\n"
         "for base in ['traditional', 'rolling_traditional', 'forecast_driven[ses]']:\n"
         "    e, n = pol[pol.policy == base], pol[pol.policy == base + '|normal']\n"
         "    rows.append(dict(policy=base, csl_normal=n.cycle_service_level.mean(),\n"
         "                     csl_empirical=e.cycle_service_level.mean(),\n"
         "                     fill_normal=n.fulfilled_demand.sum() / n.total_demand.sum(),\n"
         "                     fill_empirical=e.fulfilled_demand.sum() / e.total_demand.sum(),\n"
         "                     cost_change=e.total_cost.sum() / n.total_cost.sum() - 1))\n"
         "pd.DataFrame(rows).round(3)"),
    md("## 3. Re-run one simulation from scratch"),
    code("from app.simulation.engine import SimConfig, compare_policies\n"
         "daily = pd.read_csv(ROOT / 'datasets/processed/uci_online_retail_top100_daily.csv', parse_dates=['date'])\n"
         "prods = pd.read_csv(ROOT / 'datasets/processed/uci_online_retail_top100_products.csv')\n"
         "p = prods.iloc[0]; g = daily[daily.sku.astype(str) == str(p.sku)].sort_values('date')\n"
         "y = g.quantity.to_numpy(float); split = int(len(y) * 0.5); price = float(p.unit_price)\n"
         "cfg = SimConfig(lead_time_days=7, lead_time_std_days=2.0, service_level=0.95, ordering_cost=25.0,\n"
         "                holding_cost_annual=0.25*0.6*price, shortage_cost=0.4*price, unit_cost=0.6*price, seed=42)\n"
         "res = compare_policies(y[:split], y[split:], cfg, start_dow=g.date.iloc[0].weekday(),\n"
         "                       start_doy=g.date.iloc[0].day_of_year - 1, keep_trajectory=True)\n"
         "mine = {r.policy: r.metrics['total_cost'] for r in res['results']}\n"
         "ref = pol[pol.sku.astype(str) == str(p.sku)].set_index('policy')['total_cost']\n"
         "assert abs(mine['traditional'] - ref['traditional']) < 1e-6 and abs(mine['forecast_driven'] - ref['forecast_driven[ses]']) < 1e-6\n"
         "p.sku, mine"),
    md("## 4. Figures"),
    code("%matplotlib inline\nimport matplotlib.pyplot as plt\n"
         "s = pd.DataFrame(EXP['policies']['summary']).set_index('policy')\n"
         "ax = s[['ordering_cost','holding_cost','shortage_cost']].plot.barh(stacked=True, figsize=(8,3.2), color=['#334155','#4c6ef5','#d97706'])\n"
         "ax.set_xlabel('Total cost over evaluation period (simulated, £)'); plt.tight_layout(); plt.show()"),
    code("sw = pd.DataFrame(EXP['sensitivity']['service_level'])\nfig, ax = plt.subplots(figsize=(7,3.5))\n"
         "for k, g in sw.groupby('policy'):\n    ax.plot(g.fill_rate, g.total_cost, marker='o', label=k)\n"
         "ax.set_xlabel('achieved fill rate'); ax.set_ylabel('total cost'); ax.legend(); plt.tight_layout(); plt.show()"),
    code("fc = pd.DataFrame(EXP['forecasting']['per_product']); ses = fc[fc.model=='ses'].set_index('sku').wape\n"
         "rel = (wide['forecast_driven[ses]'] - wide['traditional']) / wide['traditional']\n"
         "rho, pv = spearmanr(ses.loc[rel.index], rel); round(rho, 3), round(pv, 3)"),
    md("## 5. Findings and limitations (from the experiment file)"),
    code("for f in EXP['findings']:\n    print('-', f)\nprint()\nfor lim in EXP['limitations']:\n    print('-', lim)"),
]
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nbf.write(nb, Path(__file__).with_name("reproduce_findings.ipynb"))
