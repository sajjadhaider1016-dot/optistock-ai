"use client";

import { Download, Play } from "lucide-react";
import { useState } from "react";
import { CostBreakdownChart, ExportButton, PolicyMetricBars, TrajectoryChart } from "@/components/charts";
import { ProductPicker, useProducts } from "@/components/ProductPicker";
import { Badge, Button, Card, CardBody, CardHeader, ErrorState, Field, Input, Notice, PageHeader, Select, Skeleton, Table, Tabs, Td, Th } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { api, ApiError, downloadUrl } from "@/lib/api";
import { fmt, policyLabel, policyShort } from "@/lib/format";
import type { SimMetrics, SimResult } from "@/types";

const ROWS: [keyof SimMetrics, string, (v: number) => string, "low" | "high" | null][] = [
  ["total_cost", "Total cost (ordering + holding + shortage)", (v) => fmt.money(v), "low"],
  ["ordering_cost", "Ordering cost", (v) => fmt.money(v), null],
  ["holding_cost", "Holding cost", (v) => fmt.money(v), null],
  ["shortage_cost", "Shortage cost (lost margin)", (v) => fmt.money(v), null],
  ["fill_rate", "Fill rate", (v) => fmt.pct(v), "high"],
  ["cycle_service_level", "Cycle service level", (v) => fmt.pct(v), "high"],
  ["stockout_days", "Stockout days", (v) => fmt.num(v), "low"],
  ["stockout_events", "Stockout events", (v) => fmt.num(v), "low"],
  ["unmet_demand", "Unmet demand (units)", (v) => fmt.num(v), "low"],
  ["average_inventory", "Average inventory (units)", (v) => fmt.num(v, 1), null],
  ["ending_inventory", "Ending inventory (units)", (v) => fmt.num(v), null],
  ["number_of_orders", "Number of orders", (v) => fmt.num(v), null],
  ["purchase_cost_reported_separately", "Purchase cost (reported separately)", (v) => fmt.money(v), null],
];

export default function SimulationPage() {
  const products = useProducts();
  const opts = useApi<{ policies: Record<string, string>; scenarios: Record<string, string>; forecasters: string[] }>("/simulation/options");
  const history = useApi<{ items: { id: number; summary: { label: string; policies: Record<string, { total_cost: number; fill_rate: number }> }; created_at: string }[] }>("/simulation/runs");
  const [source, setSource] = useState<"product" | "scenario">("product");
  const [pid, setPid] = useState<number | null>(null);
  const [scenario, setScenario] = useState("seasonal");
  const [cfg, setCfg] = useState({ lead_time_days: "", lead_time_std_days: "", service_level: "", unmet_mode: "lost_sales", forecaster: "ses", baseline_review_days: "14", dynamic_refit_every: "7", train_fraction: "0.5", seed: "42", safety_stock_method: "empirical" });
  const [res, setRes] = useState<SimResult | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [traj, setTraj] = useState("forecast_driven");

  const run = async () => {
    setBusy(true); setErr(null);
    const num = (v: string) => (v === "" ? undefined : Number(v));
    try {
      const body = {
        ...(source === "product" ? { product_id: pid } : { scenario }),
        lead_time_days: num(cfg.lead_time_days), lead_time_std_days: num(cfg.lead_time_std_days), service_level: num(cfg.service_level),
        unmet_mode: cfg.unmet_mode, forecaster: cfg.forecaster, baseline_review_days: Number(cfg.baseline_review_days),
        dynamic_refit_every: Number(cfg.dynamic_refit_every), train_fraction: Number(cfg.train_fraction), seed: Number(cfg.seed),
        safety_stock_method: cfg.safety_stock_method,
      };
      setRes(await api<SimResult>("/simulation/run", { method: "POST", json: body }));
      history.reload();
    } catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  };
  const loadRun = async (id: number) => {
    setErr(null);
    try { setRes(await api<SimResult>(`/simulation/runs/${id}`)); } catch (e) { setErr(e as ApiError); }
  };
  const c = (k: keyof typeof cfg) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setCfg({ ...cfg, [k]: e.target.value });
  const pol = res?.policies ?? [];
  const best = (k: keyof SimMetrics, dir: "low" | "high" | null) => {
    if (!dir || !pol.length) return null;
    const vals = pol.map((p) => p.metrics[k] as number);
    return dir === "low" ? Math.min(...vals) : Math.max(...vals);
  };

  return (
    <>
      <PageHeader eyebrow="Signature research feature" title="Historical Inventory Simulator"
        description="Replays history day by day under four replenishment policies (including a re-estimation ablation). All policies see the identical demand sequence, starting stock, sampled lead times and costs; parameters are estimated only from data available on each day." />
      <Card>
        <CardBody className="space-y-4">
          <div className="flex flex-wrap items-end gap-4">
            <div>
              <p className="mb-1.5 text-[12px] font-medium text-ink-600">Demand source</p>
              <Tabs value={source} onChange={setSource} items={[{ value: "product", label: "Product history (real sales)" }, { value: "scenario", label: "Synthetic scenario" }]} />
            </div>
            <div className="min-w-[280px] flex-1">
              {source === "product" ? <Field label="Product" htmlFor="sim-product"><ProductPicker id="sim-product" value={pid} onChange={setPid} products={products.data?.items} /></Field> : (
                <Field label="Scenario (synthetic)" htmlFor="scenario">
                  <Select id="scenario" value={scenario} onChange={(e) => setScenario(e.target.value)}>
                    {Object.entries(opts.data?.scenarios ?? {}).map(([k, v]) => <option key={k} value={k}>{k} — {v}</option>)}
                  </Select>
                </Field>
              )}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5 xl:grid-cols-10">
            <Field label="Lead time (d)" htmlFor="lt"><Input id="lt" type="number" min={1} placeholder="product" value={cfg.lead_time_days} onChange={c("lead_time_days")} /></Field>
            <Field label="Lead-time σ (d)" htmlFor="lts"><Input id="lts" type="number" min={0} step={0.5} placeholder="product" value={cfg.lead_time_std_days} onChange={c("lead_time_std_days")} /></Field>
            <Field label="Service level" htmlFor="ssl"><Input id="ssl" type="number" min={0.51} max={0.999} step={0.005} placeholder="product" value={cfg.service_level} onChange={c("service_level")} /></Field>
            <Field label="Unmet demand" htmlFor="um"><Select id="um" value={cfg.unmet_mode} onChange={c("unmet_mode")}><option value="lost_sales">Lost sales</option><option value="backorder">Backorders</option></Select></Field>
            <Field label="Safety stock" htmlFor="ssm"><Select id="ssm" value={cfg.safety_stock_method} onChange={c("safety_stock_method")}><option value="empirical">Empirical</option><option value="normal">Normal</option></Select></Field>
            <Field label="Forecaster" htmlFor="fc"><Select id="fc" value={cfg.forecaster} onChange={c("forecaster")}>{(opts.data?.forecasters ?? []).map((f) => <option key={f} value={f}>{f}</option>)}</Select></Field>
            <Field label="Baseline review (d)" htmlFor="br"><Input id="br" type="number" min={1} value={cfg.baseline_review_days} onChange={c("baseline_review_days")} /></Field>
            <Field label="Refit every (d)" htmlFor="rf"><Input id="rf" type="number" min={1} value={cfg.dynamic_refit_every} onChange={c("dynamic_refit_every")} /></Field>
            <Field label="Train fraction" htmlFor="tf"><Input id="tf" type="number" min={0.2} max={0.8} step={0.05} value={cfg.train_fraction} onChange={c("train_fraction")} /></Field>
            <Field label="Seed" htmlFor="seed"><Input id="seed" type="number" min={0} value={cfg.seed} onChange={c("seed")} /></Field>
          </div>
          <div className="flex items-center gap-3">
            <Button onClick={run} loading={busy} disabled={source === "product" && !pid} data-testid="run-simulation"><Play /> Run simulation</Button>
            <p className="text-[12px] text-ink-500">ML forecasters refit every cadence step and can take ~10 s per product.</p>
          </div>
        </CardBody>
      </Card>

      {err && <div className="mt-4"><ErrorState error={err} /></div>}
      {busy && !res && <Skeleton className="mt-6 h-96" />}

      {res && (
        <div className="mt-6 space-y-6">
          <Notice tone={res.demand_source === "synthetic" ? "warn" : "info"} title={res.label}>
            Train {fmt.date(res.train_period.start)} – {fmt.date(res.train_period.end)} · evaluate {fmt.date(res.test_period.start)} – {fmt.date(res.test_period.end)} ({res.test_period.days} days). {res.fairness}
            {res.demand_source === "synthetic" && " Demand is SYNTHETIC."} Costs are simulated under the stated assumptions.
          </Notice>
          <Card>
            <CardHeader title="Policy comparison" description="Best value per row in bold." action={<a href={downloadUrl(`/simulation/runs/${res.run_id}/export.csv`)} data-testid="export-sim"><Button variant="outline" size="sm"><Download /> Daily CSV</Button></a>} />
            <Table>
              <thead><tr><Th>Metric</Th>{pol.map((p) => <Th key={p.policy} className="text-right">{policyLabel(p.policy)}</Th>)}</tr></thead>
              <tbody>
                {ROWS.map(([k, label, f, dir]) => {
                  const b = best(k, dir);
                  return (
                    <tr key={k} className="hover:bg-ink-50">
                      <Td>{label}</Td>
                      {pol.map((p) => <Td key={p.policy} className={`tabular text-right ${b !== null && p.metrics[k] === b ? "font-semibold text-ink-900" : ""}`}>{f(p.metrics[k] as number)}</Td>)}
                    </tr>
                  );
                })}
              </tbody>
            </Table>
          </Card>
          <div className="grid gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader title="Cost breakdown" action={<ExportButton rows={pol.map((p) => ({ policy: p.policy, ...p.metrics }))} filename="policy_metrics.csv" />} />
              <CardBody><CostBreakdownChart rows={pol.map((p) => ({ name: policyShort(p.policy), ordering: p.metrics.ordering_cost, holding: p.metrics.holding_cost, shortage: p.metrics.shortage_cost }))} height={220} /></CardBody>
            </Card>
            <Card>
              <CardHeader title="Fill rate vs cycle service level" description="Two different service measures — never interchangeable." />
              <CardBody className="grid grid-cols-2 gap-2">
                <PolicyMetricBars policies={pol.map((p) => ({ policy: p.policy, value: p.metrics.fill_rate }))} metric="fill_rate" label="Fill rate" format={(v) => fmt.pct(v, 0)} height={200} />
                <PolicyMetricBars policies={pol.map((p) => ({ policy: p.policy, value: p.metrics.cycle_service_level }))} metric="cycle_service_level" label="Cycle service level" format={(v) => fmt.pct(v, 0)} height={200} />
              </CardBody>
            </Card>
          </div>
          <Card>
            <CardHeader title="Inventory level over time" description="Demand, on-hand stock, reorder point, purchase orders and stockout events."
              action={<><Tabs value={traj} onChange={setTraj} items={pol.map((p) => ({ value: p.policy, label: policyLabel(p.policy).split(" (")[0] }))} /><ExportButton rows={(pol.find((p) => p.policy === traj)?.trajectory ?? []) as unknown as Record<string, unknown>[]} filename={`trajectory_${traj}.csv`} /></>} />
            <CardBody>{pol.find((p) => p.policy === traj) && <TrajectoryChart policy={pol.find((p) => p.policy === traj)!} height={340} />}</CardBody>
          </Card>
          <Card>
            <CardHeader title="Policy parameters used" />
            <CardBody className="grid gap-4 md:grid-cols-3">
              {pol.map((p) => (
                <div key={p.policy} className="rounded-md bg-ink-50 p-3 text-[12px]">
                  <p className="mb-1 font-semibold text-ink-800">{p.label}</p>
                  {Object.entries(p.params).map(([k, v]) => <p key={k} className="text-ink-600"><span className="text-ink-400">{k.replace(/_/g, " ")}:</span> {typeof v === "number" ? fmt.num(v, Number.isInteger(v) ? 0 : 2) : String(v)}</p>)}
                </div>
              ))}
            </CardBody>
          </Card>
        </div>
      )}

      <Card className="mt-6">
        <CardHeader title="Simulation history" description="Stored runs in this workspace (click to reopen)." />
        <Table>
          <thead><tr><Th>When</Th><Th>Run</Th><Th className="text-right">Baseline cost</Th><Th className="text-right">Traditional cost</Th><Th className="text-right">Forecast-driven cost</Th></tr></thead>
          <tbody>
            {(history.data?.items ?? []).length === 0 && <tr><Td colSpan={5} className="text-ink-500">No runs yet.</Td></tr>}
            {(history.data?.items ?? []).map((r) => (
              <tr key={r.id} className="cursor-pointer hover:bg-ink-50" onClick={() => loadRun(r.id)}>
                <Td className="whitespace-nowrap text-ink-500">{new Date(r.created_at).toLocaleString("en-GB")}</Td>
                <Td>{r.summary.label} {r.summary.label.includes("synthetic") && <Badge tone="warn">synthetic</Badge>}</Td>
                {["baseline", "traditional", "forecast_driven"].map((k) => <Td key={k} className="tabular text-right">{fmt.money(r.summary.policies[k]?.total_cost)}</Td>)}
              </tr>
            ))}
          </tbody>
        </Table>
      </Card>
    </>
  );
}
