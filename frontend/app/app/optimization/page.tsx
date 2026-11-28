"use client";

import { Download, Play, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { CostBreakdownChart, ExportButton, LinesChart, PolicyMetricBars, TornadoChart, TrajectoryChart } from "@/components/charts";
import { ProductPicker, useProducts } from "@/components/ProductPicker";
import { WhatsAppShare } from "@/features/inventory/WhatsAppShare";
import { Badge, Button, Card, CardBody, CardHeader, ErrorState, Field, Input, Notice, PageHeader, Select, Skeleton, Slider, Stat, Table, Tabs, Td, Th } from "@/components/ui";
import { api, ApiError, downloadUrl } from "@/lib/api";
import { currencySymbol, fmt, policyLabel, policyShort } from "@/lib/format";
import type { PolicyResult, Product } from "@/types";

interface LabResult {
  demand: { mean_daily: number; std_daily: number; source: string };
  analytic: { z: number; safety_stock: number; reorder_point: number; eoq: number; order_qty: number; binding_constraints: string[]; sigma_lead_time_demand: number; expected_cycle_service_level: number; expected_fill_rate: number; orders_per_year: number; average_inventory: number; annual_cost: Record<string, number>; warnings: string[] };
  sensitivity: { cost_vs_q: Record<string, number>[]; service_level: Record<string, number>[]; lead_time: Record<string, number>[]; tornado: { parameter: string; low: number; high: number }[]; tornado_base_cost: number };
  simulation?: { demand_source: string; train_days: number; test_days: number; test_start: string; policies: PolicyResult[] };
  recommended_policy?: { policy: string; label: string; reason: string; fill_rate: number };
}

interface Params { demand_multiplier: number; mean_daily: number; std_daily: number; lead_time_days: number; lead_time_std_days: number; service_level: number; ordering_cost: number; holding_cost_annual: number; shortage_cost: number; unit_cost: number; capacity_units: number | null; budget_per_order: number | null }

const DEFAULTS: Params = { demand_multiplier: 1, mean_daily: 40, std_daily: 18, lead_time_days: 7, lead_time_std_days: 2, service_level: 0.95, ordering_cost: 25, holding_cost_annual: 0.3, shortage_cost: 0.8, unit_cost: 1.2, capacity_units: null, budget_per_order: null };

function Lab() {
  const products = useProducts();
  const [mode, setMode] = useState<"product" | "custom">("product");
  const [pid, setPid] = useState<number | null>(null);
  const [p, setP] = useState<Params>(DEFAULTS);
  const [res, setRes] = useState<LabResult | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [trajPolicy, setTrajPolicy] = useState("forecast_driven");
  const [ssm, setSsm] = useState<"empirical" | "normal">("empirical");
  const seq = useRef(0);

  // seed sliders with the selected product's parameters
  useEffect(() => {
    if (mode !== "product" || !pid || !products.data) return;
    const pr = products.data.items.find((x) => x.id === pid) as Product | undefined;
    if (!pr) return;
    setP((o) => ({ ...o, demand_multiplier: 1, lead_time_days: pr.lead_time_days, lead_time_std_days: pr.lead_time_std_days, service_level: pr.service_level, ordering_cost: pr.ordering_cost, holding_cost_annual: Number(pr.holding_cost_annual.toFixed(4)), shortage_cost: pr.shortage_cost, unit_cost: pr.unit_cost }));
  }, [pid, mode, products.data]);

  // rerun the model whenever a parameter changes (debounced)
  useEffect(() => {
    if (mode === "product" && !pid) return;
    const id = ++seq.current;
    const t = setTimeout(async () => {
      setBusy(true);
      setErr(null);
      try {
        const body: Record<string, unknown> = { ...p, simulate: true, safety_stock_method: ssm };
        if (mode === "product") { body.product_id = pid; delete body.mean_daily; delete body.std_daily; }
        const r = await api<LabResult>("/optimization/lab", { method: "POST", json: body });
        if (id === seq.current) setRes(r);
      } catch (e) { if (id === seq.current) setErr(e as ApiError); }
      finally { if (id === seq.current) setBusy(false); }
    }, 450);
    return () => clearTimeout(t);
  }, [p, pid, mode, ssm]);

  const set = <K extends keyof Params>(k: K) => (v: Params[K]) => setP((o) => ({ ...o, [k]: v }));
  const a = res?.analytic;
  const sims = res?.simulation?.policies ?? [];
  const traj = sims.find((s) => s.policy === trajPolicy) ?? sims[0];

  return (
    <div className="grid gap-6 xl:grid-cols-[340px_1fr]">
      <Card className="h-fit xl:sticky xl:top-20">
        <CardHeader title="Parameters" description="Every change re-solves the model and re-runs the simulation." action={busy ? <Badge tone="accent">solving…</Badge> : <Badge tone="ok">live</Badge>} />
        <CardBody className="space-y-5">
          <Tabs value={mode} onChange={setMode} items={[{ value: "product", label: "Product history" }, { value: "custom", label: "Custom demand" }]} />
          {mode === "product" ? (
            <>
              <Field label="Product" htmlFor="lab-product"><ProductPicker id="lab-product" value={pid} onChange={setPid} products={products.data?.items} /></Field>
              <Slider id="mult" label="Demand scenario (× history)" value={p.demand_multiplier} min={0.5} max={2} step={0.05} onChange={set("demand_multiplier")} format={(v) => `${v.toFixed(2)}×`} />
            </>
          ) : (
            <>
              <Slider id="mu" label="Mean daily demand μ" value={p.mean_daily} min={1} max={300} step={1} onChange={set("mean_daily")} />
              <Slider id="sd" label="Daily demand σ" value={p.std_daily} min={0} max={200} step={1} onChange={set("std_daily")} />
            </>
          )}
          <div>
            <p className="mb-1.5 text-[12px] font-medium text-ink-600">Safety stock in simulation</p>
            <Tabs value={ssm} onChange={setSsm} items={[{ value: "empirical", label: "Empirical" }, { value: "normal", label: "Normal" }]} />
          </div>
          <Slider id="lt" label="Lead time L (days)" value={p.lead_time_days} min={1} max={42} step={1} onChange={set("lead_time_days")} />
          <Slider id="lts" label="Lead-time uncertainty σL (days)" value={p.lead_time_std_days} min={0} max={10} step={0.5} onChange={set("lead_time_std_days")} />
          <Slider id="sl" label="Cycle service level target" value={p.service_level} min={0.8} max={0.995} step={0.005} onChange={set("service_level")} format={(v) => fmt.pct(v, 1)} />
          <Slider id="S" label={`Ordering cost S (${currencySymbol()}/order)`} value={p.ordering_cost} min={1} max={250} step={1} onChange={set("ordering_cost")} format={(v) => fmt.money(v)} />
          <Slider id="H" label={`Holding cost H (${currencySymbol()}/unit/year)`} value={p.holding_cost_annual} min={0.01} max={10} step={0.01} onChange={set("holding_cost_annual")} format={(v) => fmt.money(v, 2)} />
          <Slider id="p" label={`Shortage cost p (${currencySymbol()}/unit short)`} value={p.shortage_cost} min={0} max={20} step={0.05} onChange={set("shortage_cost")} format={(v) => fmt.money(v, 2)} />
          <div className="grid grid-cols-2 gap-3">
            <Field label="Storage cap (units)" htmlFor="cap"><Input id="cap" type="number" min={0} placeholder="none" value={p.capacity_units ?? ""} onChange={(e) => set("capacity_units")(e.target.value === "" ? null : Number(e.target.value))} /></Field>
            <Field label={`Budget / order (${currencySymbol()})`} htmlFor="bud"><Input id="bud" type="number" min={0} placeholder="none" value={p.budget_per_order ?? ""} onChange={(e) => set("budget_per_order")(e.target.value === "" ? null : Number(e.target.value))} /></Field>
          </div>
          <Field label={`Unit cost (${currencySymbol()})`} htmlFor="uc"><Input id="uc" type="number" step="0.01" min={0} value={p.unit_cost} onChange={(e) => set("unit_cost")(Number(e.target.value))} /></Field>
        </CardBody>
      </Card>

      <div className="min-w-0 space-y-6">
        {err && <ErrorState error={err} />}
        {!res ? <Skeleton className="h-[520px]" /> : (
          <>
            {res.recommended_policy && (
              <Card className="overflow-hidden">
                <div className="flex flex-wrap items-center gap-4 bg-ink-900 px-5 py-4 text-white">
                  <Sparkles className="size-5 text-accent-400" aria-hidden />
                  <div className="min-w-0 flex-1">
                    <p className="text-[12px] uppercase tracking-wide text-ink-400">Recommended policy for these assumptions</p>
                    <p className="text-[17px] font-semibold">{res.recommended_policy.label}</p>
                    <p className="text-[12.5px] text-ink-400">{res.recommended_policy.reason} · simulated fill rate {fmt.pct(res.recommended_policy.fill_rate)} · {res.simulation?.demand_source}</p>
                  </div>
                </div>
              </Card>
            )}
            {a && (
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <Stat label="Order quantity Q*" value={fmt.num(a.order_qty)} sub={a.binding_constraints.length ? `constrained by ${a.binding_constraints.join(", ").replace(/_/g, " ")} (EOQ ${fmt.num(a.eoq)})` : `= EOQ · ${fmt.num(a.orders_per_year, 1)} orders/yr`} />
                <Stat label="Reorder point" value={fmt.num(a.reorder_point)} sub={`μL ${fmt.num(res.demand.mean_daily * p.lead_time_days)} + SS ${fmt.num(a.safety_stock)}`} />
                <Stat label="Expected fill rate" value={fmt.pct(a.expected_fill_rate)} sub={`vs ${fmt.pct(a.expected_cycle_service_level)} cycle service level`} tone="ok" />
                <Stat label="Expected annual cost" value={fmt.money(a.annual_cost.total_excl_purchase)} sub="ordering + holding + shortage" />
              </div>
            )}
            {a?.warnings.map((w) => <Notice key={w} tone="warn">{w}</Notice>)}

            {sims.length > 0 && (
              <>
                <div className="grid gap-6 2xl:grid-cols-2">
                  <Card>
                    <CardHeader title="Simulated cost comparison" description={`${res.simulation?.test_days} evaluation days from ${fmt.date(res.simulation?.test_start)}; identical demand & lead times.`} action={<ExportButton rows={sims.map((s) => ({ policy: s.policy, ...s.metrics }))} filename="lab_policy_metrics.csv" />} />
                    <CardBody><CostBreakdownChart rows={sims.map((s) => ({ name: policyShort(s.policy), ordering: s.metrics.ordering_cost, holding: s.metrics.holding_cost, shortage: s.metrics.shortage_cost }))} height={200} /></CardBody>
                  </Card>
                  <Card>
                    <CardHeader title="Service-level comparison" description="Fill rate = share of demand served from stock. Cycle service level = share of replenishment cycles without a stockout." />
                    <CardBody className="grid grid-cols-2 gap-2">
                      <div><p className="mb-1 text-[12px] font-medium text-ink-500">Fill rate</p><PolicyMetricBars policies={sims.map((s) => ({ policy: s.policy, value: s.metrics.fill_rate }))} metric="fill_rate" label="Fill rate" format={(v) => fmt.pct(v, 0)} height={170} /></div>
                      <div><p className="mb-1 text-[12px] font-medium text-ink-500">Cycle service level</p><PolicyMetricBars policies={sims.map((s) => ({ policy: s.policy, value: s.metrics.cycle_service_level }))} metric="cycle_service_level" label="CSL" format={(v) => fmt.pct(v, 0)} height={170} /></div>
                    </CardBody>
                  </Card>
                </div>
                <Card>
                  <CardHeader title="Inventory trajectory" description="End-of-day on-hand stock, reorder point, purchase orders (▲) and stockout days (✕)."
                    action={<Tabs value={trajPolicy} onChange={setTrajPolicy} items={sims.map((s) => ({ value: s.policy, label: policyLabel(s.policy).split(" (")[0] }))} />} />
                  <CardBody>{traj && <TrajectoryChart policy={traj} />}</CardBody>
                </Card>
              </>
            )}

            <div className="grid gap-6 2xl:grid-cols-2">
              <Card>
                <CardHeader title="Total cost vs order quantity" description="Analytic expected annual cost; the minimum of the total curve is the EOQ." action={<ExportButton rows={res.sensitivity.cost_vs_q} filename="cost_vs_q.csv" />} />
                <CardBody>
                  <LinesChart rows={res.sensitivity.cost_vs_q} x="q" xLabel="Order quantity Q (units)" yLabel={`${currencySymbol()} / year`} xFmt={(v) => fmt.num(v)} yFmt={(v) => fmt.num(v)} refX={a?.order_qty}
                    lines={[{ key: "total_excl_purchase", name: "Total", color: "#0b1220" }, { key: "ordering", name: "Ordering", color: "#64748b", dashed: true }, { key: "holding", name: "Holding", color: "#4c6ef5", dashed: true }, { key: "shortage", name: "Shortage", color: "#d97706", dashed: true }]} />
                </CardBody>
              </Card>
              <Card>
                <CardHeader title="Service level vs cost" description="Raising the target buys fill rate with safety stock — with diminishing returns." action={<ExportButton rows={res.sensitivity.service_level} filename="service_level_sensitivity.csv" />} />
                <CardBody>
                  <LinesChart rows={res.sensitivity.service_level} x="service_level" xLabel="Cycle service level target" yLabel={`${currencySymbol()} / year`} xFmt={(v) => fmt.pct(v, 1)} yFmt={(v) => fmt.num(v)} refX={p.service_level}
                    lines={[{ key: "total_cost", name: "Total cost", color: "#0b1220" }, { key: "holding_cost", name: "Holding cost", color: "#4c6ef5", dashed: true }]} />
                </CardBody>
              </Card>
              <Card>
                <CardHeader title="Lead time sensitivity" description="Safety stock grows with √L (and with lead-time variance)." action={<ExportButton rows={res.sensitivity.lead_time} filename="lead_time_sensitivity.csv" />} />
                <CardBody>
                  <LinesChart rows={res.sensitivity.lead_time} x="lead_time_days" xLabel="Lead time (days)" yLabel="Units" xFmt={(v) => `${v}d`} yFmt={(v) => fmt.num(v)} refX={p.lead_time_days}
                    lines={[{ key: "safety_stock", name: "Safety stock", color: "#3654d8" }, { key: "reorder_point", name: "Reorder point", color: "#d97706" }]} />
                </CardBody>
              </Card>
              <Card>
                <CardHeader title="Sensitivity analysis (±25%)" description={`Change in expected annual cost from ${fmt.money(res.sensitivity.tornado_base_cost)} when one input moves.`} action={<ExportButton rows={res.sensitivity.tornado} filename="tornado.csv" />} />
                <CardBody><TornadoChart rows={res.sensitivity.tornado} /></CardBody>
              </Card>
            </div>
            <p className="text-[12px] leading-relaxed text-ink-500">Analytic results use the (s, Q) model with normally distributed lead-time demand (σ_L = √(Lσ²+μ²σ_L²)) and the standard normal loss function for expected shortages. The simulation is the same discrete-time engine used in the Policy Simulator; its numbers are simulated outcomes under these assumptions, not observed savings.</p>
          </>
        )}
      </div>
    </div>
  );
}

interface PlanRow { product_id: string; sku: string; description: string; quantity: number; unconstrained_quantity: number; shortfall_vs_rop: number; inventory_position: number; forecast_daily_demand: number; safety_stock: number; reorder_point: number; eoq: number; expected_arrival: string | null; cost_estimate: Record<string, number>; explanation: string[]; warnings: string[] }
interface MultiResult { run_id: number; status: string; method: string; objective: number | null; plans: PlanRow[]; totals: { spend: number; volume: number; budget: number | null; capacity: number | null; budget_binding: boolean; capacity_binding: boolean; products_ordered: number } }

function MultiProduct() {
  const [budget, setBudget] = useState("1500");
  const [capacity, setCapacity] = useState("15");
  const [sl, setSl] = useState("0.95");
  const [res, setRes] = useState<MultiResult | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [onlyOrders, setOnlyOrders] = useState(true);
  const run = async () => {
    setBusy(true); setErr(null);
    try {
      setRes(await api<MultiResult>("/optimization/plan", { method: "POST", json: { budget: budget === "" ? null : Number(budget), capacity: capacity === "" ? null : Number(capacity), service_level: Number(sl) } }));
    } catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  };
  const rows = (res?.plans ?? []).filter((r) => !onlyOrders || r.unconstrained_quantity > 0);
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Constrained multi-product replenishment (MILP)" description="min Σ cycle cost(q) + p·(D/EOQ)·gap  s.t.  Σ c·q ≤ budget, Σ v·q ≤ capacity, q = pack·n, q ≥ MOQ·y, q ≤ target·y. Solved with SciPy/HiGHS." />
        <CardBody className="grid gap-4 sm:grid-cols-4 sm:items-end">
          <Field label={`Purchasing budget (${currencySymbol()})`} htmlFor="mb"><Input id="mb" type="number" min={0} value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="unlimited" /></Field>
          <Field label="Free storage capacity (m³)" htmlFor="mc" hint="Unit volume per product is set in Inventory Planning"><Input id="mc" type="number" min={0} value={capacity} onChange={(e) => setCapacity(e.target.value)} placeholder="unlimited" /></Field>
          <Field label="Service level" htmlFor="msl"><Select id="msl" value={sl} onChange={(e) => setSl(e.target.value)}>{["0.9", "0.95", "0.975", "0.99"].map((v) => <option key={v} value={v}>{(Number(v) * 100).toFixed(1)}%</option>)}</Select></Field>
          <Button onClick={run} loading={busy} data-testid="run-optimization"><Play /> Optimize orders</Button>
        </CardBody>
      </Card>
      {err && <ErrorState error={err} />}
      {res && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Solver" value={res.status} sub={res.method} />
            <Stat label="Planned spend" value={fmt.money(res.totals.spend)} sub={res.totals.budget !== null ? `of ${fmt.money(res.totals.budget)} ${res.totals.budget_binding ? "· binding" : ""}` : "no budget limit"} tone={res.totals.budget_binding ? "warn" : "ok"} />
            <Stat label="Storage used" value={`${fmt.num(res.totals.volume, 2)} m³`} sub={res.totals.capacity !== null ? `of ${fmt.num(res.totals.capacity, 1)} m³ ${res.totals.capacity_binding ? "· binding" : ""}` : "no capacity limit"} tone={res.totals.capacity_binding ? "warn" : "ok"} />
            <Stat label="Products ordered" value={fmt.num(res.totals.products_ordered)} sub={`of ${res.plans.filter((p) => p.unconstrained_quantity > 0).length} below reorder point`} />
          </div>
          <Card>
            <CardHeader title="Recommended orders" action={<>
              <label className="flex items-center gap-1.5 text-[12px] text-ink-600"><input type="checkbox" checked={onlyOrders} onChange={(e) => setOnlyOrders(e.target.checked)} /> only products needing an order</label>
              <WhatsAppShare lines={res.plans.filter((r) => r.quantity > 0).map((r) => ({ sku: r.sku, description: r.description, qty: r.quantity, arrival: r.expected_arrival }))} />
              <a href={downloadUrl(`/optimization/runs/${res.run_id}/export.csv`)}><Button size="sm" variant="outline"><Download /> CSV</Button></a>
            </>} />
            <Table>
              <thead><tr><Th>SKU</Th><Th>Product</Th><Th className="text-right">Position</Th><Th className="text-right">Forecast/day</Th><Th className="text-right">SS</Th><Th className="text-right">ROP</Th><Th className="text-right">Needed</Th><Th className="text-right">Optimal</Th><Th className="text-right">Purchase</Th><Th>Arrival</Th><Th>Why</Th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.product_id} className="hover:bg-ink-50">
                    <Td className="font-mono text-[12px]">{r.sku}</Td>
                    <Td className="max-w-[180px] truncate">{r.description}</Td>
                    <Td className="tabular text-right">{fmt.num(r.inventory_position)}</Td>
                    <Td className="tabular text-right">{fmt.num(r.forecast_daily_demand, 1)}</Td>
                    <Td className="tabular text-right">{fmt.num(r.safety_stock)}</Td>
                    <Td className="tabular text-right">{fmt.num(r.reorder_point)}</Td>
                    <Td className="tabular text-right">{fmt.num(r.unconstrained_quantity)}</Td>
                    <Td className={`tabular text-right font-semibold ${r.quantity < r.unconstrained_quantity ? "text-warn-600" : ""}`}>{fmt.num(r.quantity)}</Td>
                    <Td className="tabular text-right">{fmt.money(r.cost_estimate.purchase)}</Td>
                    <Td className="whitespace-nowrap">{r.expected_arrival ? fmt.shortDate(r.expected_arrival) : "–"}</Td>
                    <Td className="max-w-[300px] text-[12px] text-ink-600">{r.explanation.join(" ")}{r.warnings.slice(0, 2).map((w) => <span key={w} className="mt-0.5 block text-warn-600">{w}</span>)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </Card>
        </>
      )}
    </div>
  );
}

export default function OptimizationPage() {
  const [tab, setTab] = useState<"lab" | "multi">("lab");
  return (
    <>
      <PageHeader eyebrow="Operations research" title="Optimization Lab" description="Explore how demand, lead time, service targets and costs move the optimal policy — analytically, by simulation, and jointly across products under budget and storage constraints."
        actions={<Tabs value={tab} onChange={setTab} items={[{ value: "lab", label: "Single-product lab" }, { value: "multi", label: "Multi-product plan" }]} />} />
      {tab === "lab" ? <Lab /> : <MultiProduct />}
    </>
  );
}
