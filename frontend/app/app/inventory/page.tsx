"use client";

import { Download, Save, ShoppingCart, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { CostBreakdownChart } from "@/components/charts";
import { ParametersImport } from "@/features/inventory/ParametersImport";
import { WhatsAppShare } from "@/features/inventory/WhatsAppShare";
import { Badge, Button, Card, CardBody, CardHeader, ErrorState, Field, Input, Notice, PageHeader, Select, Skeleton, Table, Tabs, Td, Th } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { api, ApiError, downloadUrl } from "@/lib/api";
import { currencySymbol, fmt } from "@/lib/format";
import type { Plan, Product } from "@/types";

const STATUS_TONE = { reorder: "risk", watch: "warn", ok: "ok", error: "neutral" } as const;

function Detail({ plan, onClose, onChanged }: { plan: Plan; onClose: () => void; onChanged: () => void }) {
  const prod = useApi<Product & { inventory: { on_hand: number } | null; on_order: number }>(`/products/${plan.product_id}`, [plan.product_id]);
  const [form, setForm] = useState<Record<string, string>>({});
  const [onHand, setOnHand] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (!prod.data) return;
    const p = prod.data;
    setForm({ unit_cost: String(p.unit_cost), ordering_cost: String(p.ordering_cost), holding_rate_annual: String(p.holding_rate_annual), shortage_cost: String(p.shortage_cost), lead_time_days: String(p.lead_time_days), lead_time_std_days: String(p.lead_time_std_days), moq: String(p.moq), pack_size: String(p.pack_size), service_level: String(p.service_level) });
    setOnHand(String(p.inventory?.on_hand ?? 0));
  }, [prod.data]);
  const fields: [string, string, string][] = [
    ["unit_cost", `Unit cost (${currencySymbol()})`, "0.01"], ["ordering_cost", `Ordering cost S (${currencySymbol()}/order)`, "1"], ["holding_rate_annual", "Holding rate (per year, × unit cost)", "0.01"],
    ["shortage_cost", `Shortage cost (${currencySymbol()}/unit)`, "0.01"], ["lead_time_days", "Lead time L (days)", "1"], ["lead_time_std_days", "Lead-time σ (days)", "0.5"],
    ["moq", "Supplier MOQ (units)", "1"], ["pack_size", "Pack size", "1"], ["service_level", "Target cycle service level", "0.005"],
  ];
  const save = async () => {
    setSaving(true); setErr(null); setMsg(null);
    try {
      const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, k === "pack_size" ? parseInt(v, 10) : Number(v)]));
      await api(`/products/${plan.product_id}`, { method: "PATCH", json: body });
      if (Number(onHand) !== (prod.data?.inventory?.on_hand ?? 0)) await api(`/products/${plan.product_id}/inventory`, { method: "PUT", json: { on_hand: Number(onHand) } });
      setMsg("Saved. Recommendation recalculated.");
      onChanged();
    } catch (e) { setErr(e as ApiError); } finally { setSaving(false); }
  };
  const createPO = async () => {
    setErr(null); setMsg(null);
    try {
      const po = await api<{ quantity: number; expected_arrival: string }>(`/products/${plan.product_id}/purchase-orders`, { method: "POST", json: { quantity: plan.recommended_qty } });
      setMsg(`Purchase order recorded: ${fmt.num(po.quantity)} units, expected ${fmt.date(po.expected_arrival)}. It now counts as on-order.`);
      onChanged();
    } catch (e) { setErr(e as ApiError); }
  };
  const c = plan.expected_annual_cost;
  return (
    <Card className="sticky top-20">
      <CardHeader title={<span className="font-mono">{plan.sku}</span>} description={plan.description} action={<button onClick={onClose} aria-label="Close detail" className="text-ink-400 hover:text-ink-700"><X className="size-4" /></button>} />
      <CardBody className="space-y-4">
        <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-[13px]">
          {[
            ["Inventory position", `${fmt.num(plan.on_hand)} + ${fmt.num(plan.on_order)} − ${fmt.num(plan.backorders)} = ${fmt.num(plan.inventory_position)}`],
            ["Daily demand (μ)", `${fmt.num(plan.mean_daily_demand, 1)} ${plan.method === "forecast" ? "(forecast)" : "(historical)"}`],
            ["σ (daily)", `${fmt.num(plan.sigma_daily, 1)} — ${plan.sigma_basis}`],
            ["Lead-time demand", fmt.num(plan.lead_time_demand, 1)],
            ["Safety stock", plan.safety_stock_method === "empirical" ? `${fmt.num(plan.safety_stock, 1)} (bootstrap, ${fmt.pct(plan.service_level, 1)} quantile)` : `${fmt.num(plan.safety_stock, 1)} (z = ${plan.z.toFixed(3)})`],
            ["Reorder point", fmt.num(plan.reorder_point, 1)],
            ["EOQ", fmt.num(plan.eoq, 0)],
            ["Expected fill rate (normal approx.)", fmt.pct(plan.expected_fill_rate)],
          ].map(([k, v]) => (<div key={k} className="contents"><span className="text-ink-500">{k}</span><span className="tabular text-right text-ink-900">{v}</span></div>))}
        </div>
        <div className="rounded-md border border-ink-200 bg-ink-50 p-3 text-[13px]">
          <p className="font-semibold text-ink-900">Recommendation: {plan.recommended_qty > 0 ? `order ${fmt.num(plan.recommended_qty)} units` : "no order"}</p>
          {plan.expected_arrival && <p className="text-ink-500">Expected arrival {fmt.date(plan.expected_arrival)}</p>}
          <ul className="mt-2 list-disc space-y-1 pl-4 text-ink-600">{plan.explanation.map((e) => <li key={e}>{e}</li>)}</ul>
          {plan.recommended_qty > 0 && <Button size="sm" className="mt-3" onClick={createPO}><ShoppingCart /> Record purchase order</Button>}
        </div>
        {plan.warnings.map((w) => <Notice key={w} tone="warn">{w}</Notice>)}
        <div>
          <p className="mb-1 text-[12px] font-medium uppercase tracking-wide text-ink-500">Expected annual cost (analytic, normal approximation)</p>
          <CostBreakdownChart height={120} rows={[{ name: "Per year", ordering: c.ordering, holding: c.holding, shortage: c.shortage }]} />
          <p className="text-[12px] text-ink-500">Total excl. purchase {fmt.money(c.total_excl_purchase)} · purchase {fmt.money(c.purchase)} (reported separately)</p>
        </div>
        <div className="border-t border-ink-100 pt-4">
          <div className="mb-2 flex items-center justify-between">
            <p className="text-[13px] font-semibold text-ink-900">Parameters</p>
            {prod.data?.params_assumed && <Badge tone="warn">assumed defaults</Badge>}
          </div>
          {!prod.data ? <Skeleton className="h-40" /> : (
            <div className="grid grid-cols-2 gap-3">
              <Field label="On-hand stock (units)" htmlFor="onhand"><Input id="onhand" type="number" min={0} value={onHand} onChange={(e) => setOnHand(e.target.value)} /></Field>
              {fields.map(([k, label, step]) => (
                <Field key={k} label={label} htmlFor={k}><Input id={k} type="number" step={step} min={0} value={form[k] ?? ""} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></Field>
              ))}
            </div>
          )}
          {err && <div className="mt-3"><ErrorState error={err} /></div>}
          {msg && <Notice className="mt-3">{msg}</Notice>}
          <Button className="mt-3" size="sm" onClick={save} loading={saving}><Save /> Save & recalculate</Button>
        </div>
      </CardBody>
    </Card>
  );
}

export default function InventoryPage() {
  const [method, setMethod] = useState<"forecast" | "historical">("forecast");
  const [ssm, setSsm] = useState<"empirical" | "normal">("empirical");
  const [sl, setSl] = useState<string>("");
  const [status, setStatus] = useState<string>("");
  const [sel, setSel] = useState<number | null>(null);
  const q = `/inventory/recommendations?method=${method}&model=ses&ss_method=${ssm}${sl ? `&service_level=${sl}` : ""}`;
  const { data, error, loading, reload } = useApi<{ items: Plan[] }>(q, [q]);
  const items = useMemo(() => (data?.items ?? []).filter((p) => !status || p.status === status), [data, status]);
  const selected = data?.items.find((p) => p.product_id === sel) ?? null;
  const counts = useMemo(() => {
    const c = { reorder: 0, watch: 0, ok: 0 } as Record<string, number>;
    data?.items.forEach((p) => (c[p.status] = (c[p.status] ?? 0) + 1));
    return c;
  }, [data]);

  return (
    <>
      <PageHeader eyebrow="Mathematical engine" title="Inventory Planning"
        description="Safety stock, reorder point, EOQ and a constrained order quantity for every product, computed from its demand history and parameters. Click a row for the full derivation."
        actions={<>
          <WhatsAppShare lines={(data?.items ?? []).filter((p) => p.recommended_qty > 0).map((p) => ({ sku: p.sku, description: p.description, qty: p.recommended_qty, arrival: p.expected_arrival }))} />
          <a href={downloadUrl(`/inventory/recommendations/export.csv?method=${method}&ss_method=${ssm}${sl ? `&service_level=${sl}` : ""}`)}><Button variant="outline" size="sm"><Download /> Export CSV</Button></a>
        </>} />
      <ParametersImport onApplied={reload} />
      <Card className="mb-5">
        <CardBody className="flex flex-wrap items-end gap-4">
          <div>
            <p className="mb-1.5 text-[12px] font-medium text-ink-600">Demand estimate</p>
            <Tabs value={method} onChange={setMethod} items={[{ value: "forecast", label: "Forecast-based (SES + backtest σ)" }, { value: "historical", label: "Traditional (historical μ, σ)" }]} />
          </div>
          <div>
            <p className="mb-1.5 text-[12px] font-medium text-ink-600">Safety stock</p>
            <Tabs value={ssm} onChange={setSsm} items={[{ value: "empirical", label: "Empirical (bootstrap)" }, { value: "normal", label: "Normal formula" }]} />
          </div>
          <div className="w-52">
            <Field label="Service level override" htmlFor="sl">
              <Select id="sl" value={sl} onChange={(e) => setSl(e.target.value)}>
                <option value="">Per-product target</option>
                {["0.9", "0.95", "0.975", "0.99"].map((v) => <option key={v} value={v}>{(Number(v) * 100).toFixed(1)}% cycle service level</option>)}
              </Select>
            </Field>
          </div>
          <div className="w-44">
            <Field label="Status" htmlFor="status">
              <Select id="status" value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="">All ({data?.items.length ?? 0})</option>
                <option value="reorder">Reorder ({counts.reorder})</option>
                <option value="watch">Watch ({counts.watch})</option>
                <option value="ok">OK ({counts.ok})</option>
              </Select>
            </Field>
          </div>
        </CardBody>
      </Card>
      {error && <ErrorState error={error} onRetry={reload} />}
      <div className={selected ? "grid gap-6 xl:grid-cols-[1fr_440px]" : ""}>
        <Card>
          {loading && !data ? <CardBody><Skeleton className="h-96" /><p className="mt-3 text-[13px] text-ink-500">Fitting forecasts and backtests for each product…</p></CardBody> : (
            <Table>
              <thead><tr><Th>Status</Th><Th>SKU</Th><Th>Product</Th><Th className="text-right">Position</Th><Th className="text-right">μ/day</Th><Th className="text-right">L (d)</Th><Th className="text-right">Safety stock</Th><Th className="text-right">ROP</Th><Th className="text-right">EOQ</Th><Th className="text-right">Order qty</Th><Th className="text-right">Cost / yr</Th></tr></thead>
              <tbody>
                {items.map((p) => (
                  <tr key={p.product_id} onClick={() => setSel(p.product_id)} className={`cursor-pointer ${sel === p.product_id ? "bg-accent-50" : "hover:bg-ink-50"}`} data-testid="plan-row">
                    <Td><Badge tone={STATUS_TONE[p.status] ?? "neutral"}>{p.status}</Badge></Td>
                    <Td className="font-mono text-[12px]">{p.sku}</Td>
                    <Td className="max-w-[200px] truncate">{p.description}</Td>
                    <Td className="tabular text-right">{fmt.num(p.inventory_position)}</Td>
                    <Td className="tabular text-right">{fmt.num(p.mean_daily_demand, 1)}</Td>
                    <Td className="tabular text-right">{fmt.num(p.lead_time_days)}</Td>
                    <Td className="tabular text-right">{fmt.num(p.safety_stock)}</Td>
                    <Td className="tabular text-right">{fmt.num(p.reorder_point)}</Td>
                    <Td className="tabular text-right">{fmt.num(p.eoq)}</Td>
                    <Td className="tabular text-right font-semibold">{p.recommended_qty ? fmt.num(p.recommended_qty) : "–"}</Td>
                    <Td className="tabular text-right">{fmt.money(p.expected_annual_cost?.total_excl_purchase)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
        {selected && <Detail plan={selected} onClose={() => setSel(null)} onChanged={reload} />}
      </div>
    </>
  );
}
