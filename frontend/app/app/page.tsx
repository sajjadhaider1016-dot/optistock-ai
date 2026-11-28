"use client";

import { AlertTriangle, ArrowRight, Boxes, Clock, FlaskConical, LineChart, PackageCheck, Upload, Wallet } from "lucide-react";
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
  status_counts?: { reorder: number; watch: number; ok: number };
  order_value_due?: number;
}

/* eslint-disable @typescript-eslint/no-explicit-any */
function StockHealth({ counts, due }: { counts: { reorder: number; watch: number; ok: number }; due: number }) {
  const total = counts.reorder + counts.watch + counts.ok || 1;
  const seg = [
    { k: "reorder", label: "Order now", n: counts.reorder, cls: "bg-risk-600" },
    { k: "watch", label: "Watch", n: counts.watch, cls: "bg-warn-600" },
    { k: "ok", label: "Healthy", n: counts.ok, cls: "bg-ok-600" },
  ];
  return (
    <Card>
      <CardHeader title="Stock health" description="Every product classified by its inventory position against its reorder point." />
      <CardBody>
        <div className="flex h-3 overflow-hidden rounded-full bg-ink-100" role="img" aria-label={`${counts.reorder} order now, ${counts.watch} watch, ${counts.ok} healthy`}>
          {seg.map((x) => x.n > 0 && <div key={x.k} className={x.cls} style={{ width: `${(x.n / total) * 100}%` }} />)}
        </div>
        <div className="mt-4 grid grid-cols-3 gap-3">
          {seg.map((x) => (
            <Link key={x.k} href={`/app/inventory`} className="rounded-lg border border-ink-100 p-3 hover:border-ink-200 hover:bg-ink-50">
              <p className="flex items-center gap-1.5 text-[12px] text-ink-500"><span className={`size-2 rounded-full ${x.cls}`} />{x.label}</p>
              <p className="tabular mt-1 text-[22px] font-semibold text-ink-900">{x.n}</p>
            </Link>
          ))}
        </div>
        <p className="mt-4 text-[13px] text-ink-600">Recommended purchases due now: <b className="tabular text-ink-900">{fmt.money(due)}</b> <span className="text-ink-400">(incl. ordering cost)</span></p>
      </CardBody>
    </Card>
  );
}

function HeadlineEvidence() {
  const list = useApi<{ items: { id: string; kind: string }[] }>("/experiments");
  const id = list.data?.items.find((x) => x.kind === "benchmark")?.id;
  const exp = useApi<any>(id ? `/experiments/${id}` : null, [id]);
  const rows: any[] = exp.data?.policies?.summary ?? [];
  const n = rows.find((r) => r.policy === "traditional|normal");
  const e = rows.find((r) => r.policy === "traditional");
  const test = (exp.data?.policies?.paired_tests ?? []).find((t: any) => t.comparison === "traditional − traditional|normal");
  return (
    <Card className="flex flex-col overflow-hidden border-ink-900">
      <div className="relative flex-1 bg-ink-900 p-5 text-white">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(76,110,245,0.3),transparent_60%)]" />
        <div className="relative">
          <p className="flex items-center gap-2 text-[11.5px] font-semibold uppercase tracking-[0.1em] text-accent-400"><FlaskConical className="size-3.5" aria-hidden /> Headline evidence · 50 real products</p>
          {n && e ? (
            <>
              <p className="mt-3 text-[13px] text-ink-300">Achieved service vs a 95% target, same policy, same demand</p>
              <div className="mt-2 flex items-end gap-3">
                <span className="tabular text-[28px] font-semibold text-ink-400 line-through decoration-1">{fmt.pct(n.cycle_service_level, 1)}</span>
                <ArrowRight className="mb-2.5 size-5 text-ink-500" aria-hidden />
                <span className="tabular text-[40px] font-semibold leading-none">{fmt.pct(e.cycle_service_level, 1)}</span>
              </div>
              <p className="mt-2 text-[13px] text-ink-300">Textbook formula → distribution-free safety stock. Total cost <b className="text-white">{fmt.signedPct(e.total_cost / n.total_cost - 1)}</b>{test?.p_value != null && <> · per-SKU p = {test.p_value.toFixed(3)}</>}.</p>
            </>
          ) : <Skeleton className="mt-3 h-20 bg-white/10" />}
          <Link href="/app/research" className="mt-4 inline-flex items-center gap-1 text-[13px] font-medium text-accent-400 hover:text-white">See the full evidence <ArrowRight className="size-3.5" aria-hidden /></Link>
        </div>
      </div>
    </Card>
  );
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
      <PageHeader eyebrow="Overview" title="Inventory at a glance"
        description={<>Demand history {fmt.date(data.dataset.start_date)} – {fmt.date(data.dataset.end_date)} <Badge tone={src.tone} className="ml-1 align-middle">{src.label}</Badge> · recommendations recomputed from the data on every visit</>}
        actions={<><Link href="/app/forecasting"><Button variant="outline" size="sm"><LineChart /> Run forecast</Button></Link><Link href="/app/inventory"><Button size="sm"><Boxes /> Plan replenishment</Button></Link></>} />

      {k.inventory_is_assumed && (
        <div className="mb-5 flex flex-wrap items-center gap-3 rounded-lg border border-warn-600/20 bg-warn-50 px-4 py-3">
          <AlertTriangle className="size-4 shrink-0 text-warn-600" aria-hidden />
          <p className="min-w-0 flex-1 text-[13px] text-ink-700"><b className="text-ink-900">Stock levels and costs are still assumptions.</b> The sales history is real; on-hand stock, lead times and costs are documented defaults until you import your own.</p>
          <Link href="/app/inventory"><Button size="sm" variant="outline"><Upload /> Import your stock & costs</Button></Link>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Products" value={fmt.num(k.total_products)} sub="in active dataset" icon={<Boxes />} />
        <Stat label="Inventory value" value={fmt.money(k.inventory_value)} sub="Σ on-hand × unit cost" icon={<Wallet />} />
        <Stat label="Requiring reorder" value={fmt.num(k.products_requiring_reorder)} sub="inventory position ≤ reorder point" tone="warn" icon={<PackageCheck />} />
        <Stat label="Stockout risk" value={fmt.num(k.stockout_risk_products)} sub={k.stockout_risk_definition} tone="risk" icon={<AlertTriangle />} />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1.35fr_1fr]">
        {data.status_counts && <StockHealth counts={data.status_counts} due={data.order_value_due ?? 0} />}
        <HeadlineEvidence />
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
