"use client";

import { AlertTriangle, Boxes, Clock, LineChart, PackageCheck, Wallet } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { RankingChart } from "@/components/charts";
import { Badge, Button, Card, CardBody, CardHeader, Empty, ErrorState, Notice, PageHeader, Skeleton, Stat, Table, Td, Th } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { api } from "@/lib/api";
import { fmt, SOURCE_LABEL } from "@/lib/format";
import type { Plan } from "@/types";

interface Summary {
  dataset: null | { id: number; name: string; source: string; start_date: string; end_date: string };
  kpis: { total_products: number; inventory_value: number; products_requiring_reorder: number; stockout_risk_products: number; stockout_risk_definition: string; avg_forecast_wape_recent_runs: number | null; forecast_runs_counted: number; inventory_is_assumed: boolean };
  demand_classes: Record<string, number>;
  top_reorders: Plan[];
  recent_activity: { kind: string; id: number; label: string; created_at: string; product_id?: number }[];
  method_note: string;
}

export default function Dashboard() {
  const { data, error, loading, reload } = useApi<Summary>("/inventory/summary");
  const ranking = useApi<{ items: { sku: string; description: string; total_units: number }[] }>(data?.dataset ? `/datasets/${data.dataset.id}/demand-ranking?limit=15` : null, [data?.dataset?.id]);
  const [loadingSample, setLoadingSample] = useState(false);

  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (loading || !data) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-10 w-80" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-[116px]" />)}</div>
        <p className="text-[13px] text-ink-500">Computing forecasts and reorder points for every product…</p>
      </div>
    );
  }
  if (!data.dataset) {
    return (
      <>
        <PageHeader title="Dashboard" description="No active dataset yet." />
        <Empty title="Load data to begin" action={
          <div className="flex gap-2">
            <Button loading={loadingSample} onClick={async () => { setLoadingSample(true); await api("/datasets/sample", { method: "POST", json: { kind: "uci" } }); setLoadingSample(false); reload(); }}>Load UCI sample</Button>
            <Link href="/app/data"><Button variant="outline">Upload your data</Button></Link>
          </div>
        }>Use the public UCI Online Retail sample, or upload your own transaction history (CSV/XLSX).</Empty>
      </>
    );
  }
  const k = data.kpis;
  const src = SOURCE_LABEL[data.dataset.source] ?? { label: data.dataset.source, tone: "accent" as const };
  return (
    <>
      <PageHeader eyebrow="Overview" title="Dashboard"
        description={<>Active dataset: <span className="font-medium text-ink-700">{data.dataset.name}</span> · {fmt.date(data.dataset.start_date)} – {fmt.date(data.dataset.end_date)} <Badge tone={src.tone} className="ml-1 align-middle">{src.label}</Badge></>}
        actions={<><Link href="/app/forecasting"><Button variant="outline" size="sm"><LineChart /> Run forecast</Button></Link><Link href="/app/inventory"><Button size="sm"><Boxes /> Plan replenishment</Button></Link></>} />

      {k.inventory_is_assumed && (
        <Notice tone="warn" className="mb-5" title="On-hand stock and cost parameters are assumptions">
          The source data contain sales only. Inventory positions, lead times and costs are documented assumptions until you edit them in Inventory Planning. Values that depend on them (inventory value, reorder status) are illustrative.
        </Notice>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Products" value={fmt.num(k.total_products)} sub="in active dataset" icon={<Boxes />} />
        <Stat label="Inventory value" value={fmt.money(k.inventory_value)} sub="Σ on-hand × unit cost" icon={<Wallet />} />
        <Stat label="Requiring reorder" value={fmt.num(k.products_requiring_reorder)} sub="inventory position ≤ reorder point" tone="warn" icon={<PackageCheck />} />
        <Stat label="Stockout risk" value={fmt.num(k.stockout_risk_products)} sub={k.stockout_risk_definition} tone="risk" icon={<AlertTriangle />} />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1.35fr_1fr]">
        <Card>
          <CardHeader title="Recommended orders" description={data.method_note} action={<Link href="/app/inventory"><Button variant="ghost" size="sm">View all</Button></Link>} />
          <Table>
            <thead><tr><Th>SKU</Th><Th>Product</Th><Th className="text-right">Position</Th><Th className="text-right">ROP</Th><Th className="text-right">Order qty</Th><Th className="text-right">Est. cost</Th></tr></thead>
            <tbody>
              {data.top_reorders.length === 0 && <tr><Td colSpan={6} className="py-8 text-center text-ink-500">No product is at or below its reorder point.</Td></tr>}
              {data.top_reorders.map((p) => (
                <tr key={p.product_id} className="hover:bg-ink-50">
                  <Td className="font-mono text-[12px]">{p.sku}</Td>
                  <Td className="max-w-[220px] truncate">{p.description}</Td>
                  <Td className="tabular text-right">{fmt.num(p.inventory_position)}</Td>
                  <Td className="tabular text-right">{fmt.num(p.reorder_point)}</Td>
                  <Td className="tabular text-right font-semibold">{fmt.num(p.recommended_qty)}</Td>
                  <Td className="tabular text-right">{fmt.money(p.order_cost_estimate)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Forecasting performance" description="Pooled from your most recent forecast runs (rolling-origin backtests)." />
            <CardBody>
              {k.avg_forecast_wape_recent_runs === null ? (
                <p className="text-[13px] text-ink-500">No forecast runs yet. <Link className="font-medium text-accent-600 hover:underline" href="/app/forecasting">Run one</Link> to measure accuracy.</p>
              ) : (
                <div className="flex items-end gap-4">
                  <p className="tabular text-[30px] font-semibold leading-none text-ink-900">{fmt.pct(k.avg_forecast_wape_recent_runs)}</p>
                  <p className="pb-0.5 text-[12px] text-ink-500">mean WAPE over {k.forecast_runs_counted} run(s)<br />(Σ|error| / Σ demand; lower is better)</p>
                </div>
              )}
              <div className="mt-5">
                <p className="mb-2 text-[12px] font-medium uppercase tracking-wide text-ink-500">Demand patterns (Syntetos–Boylan)</p>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(data.demand_classes).map(([c, n]) => <Badge key={c} tone={c === "smooth" ? "ok" : c === "lumpy" ? "risk" : "warn"}>{c} · {n}</Badge>)}
                </div>
                <p className="mt-2 text-[12px] leading-relaxed text-ink-500">Lumpy and intermittent items violate the normal-demand assumption behind classic safety-stock formulas — check them in the simulator.</p>
              </div>
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="Recent activity" />
            <ul className="divide-y divide-ink-100">
              {data.recent_activity.length === 0 && <li className="px-5 py-6 text-[13px] text-ink-500">Nothing yet.</li>}
              {data.recent_activity.map((a) => (
                <li key={a.kind + a.id} className="flex items-center gap-3 px-5 py-2.5 text-[13px]">
                  <Clock className="size-3.5 text-ink-400" aria-hidden />
                  <Badge tone={a.kind === "simulation" ? "accent" : a.kind === "optimization" ? "ok" : "neutral"}>{a.kind}</Badge>
                  <span className="min-w-0 flex-1 truncate text-ink-700">{a.label}</span>
                  <span className="text-[12px] text-ink-400">{new Date(a.created_at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>

      <Card className="mt-6">
        <CardHeader title="Product demand ranking" description="Total cleaned units sold over the dataset period (top 15)." />
        <CardBody>
          {ranking.data ? <RankingChart rows={ranking.data.items.map((r) => ({ label: `${r.sku} ${(r.description || "").slice(0, 18).toLowerCase()}`, value: r.total_units }))} /> : <Skeleton className="h-[360px]" />}
        </CardBody>
      </Card>
    </>
  );
}
