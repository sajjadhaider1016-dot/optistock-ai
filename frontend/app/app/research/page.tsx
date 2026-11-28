"use client";

import { Download, FileText } from "lucide-react";
import { useEffect, useState } from "react";
import { CostBreakdownChart, ExportButton, FrontierChart, LinesChart } from "@/components/charts";
import { Badge, Button, Card, CardBody, CardHeader, Empty, ErrorState, Field, Notice, PageHeader, Select, Skeleton, Table, Td, Th } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { downloadUrl } from "@/lib/api";
import { fmt, policyLabel, policyShort } from "@/lib/format";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Exp = any;

function PolicyTable({ rows }: { rows: Exp[] }) {
  const minCost = Math.min(...rows.map((r) => r.total_cost));
  return (
    <Table>
      <thead><tr><Th>Policy</Th><Th className="text-right">Total cost</Th><Th className="text-right">Ordering</Th><Th className="text-right">Holding</Th><Th className="text-right">Shortage</Th><Th className="text-right">Fill rate</Th><Th className="text-right">Mean CSL</Th><Th className="text-right">Stockout days</Th><Th className="text-right">Orders</Th></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.policy + (r.demand_class ?? "")} className={r.total_cost === minCost ? "bg-accent-50/60" : "hover:bg-ink-50"}>
            <Td className="font-medium">{policyLabel(r.policy)}</Td>
            <Td className="tabular text-right">{fmt.money(r.total_cost, 0, "GBP")}</Td>
            <Td className="tabular text-right">{fmt.money(r.ordering_cost, 0, "GBP")}</Td>
            <Td className="tabular text-right">{fmt.money(r.holding_cost, 0, "GBP")}</Td>
            <Td className="tabular text-right">{fmt.money(r.shortage_cost, 0, "GBP")}</Td>
            <Td className="tabular text-right">{fmt.pct(r.fill_rate)}</Td>
            <Td className="tabular text-right">{fmt.pct(r.cycle_service_level)}</Td>
            <Td className="tabular text-right">{fmt.num(r.stockout_days, 1)}</Td>
            <Td className="tabular text-right">{fmt.num(r.number_of_orders)}</Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

export default function ResearchPage() {
  const list = useApi<{ items: { id: string; name: string; kind: string; timestamp: string; n_products: number }[] }>("/experiments");
  const [id, setId] = useState<string | null>(null);
  useEffect(() => { if (!id && list.data?.items.length) setId(list.data.items[0].id); }, [list.data, id]);
  const exp = useApi<Exp>(id ? `/experiments/${id}` : null, [id]);
  const e = exp.data;

  if (list.error) return <ErrorState error={list.error} onRetry={list.reload} />;
  if (list.data && !list.data.items.length) return <Empty title="No experiments recorded">Run <code>python scripts/run_benchmark.py</code> to generate reproducible evidence.</Empty>;

  const m = e?.meta;
  const frontier = e ? Object.values(
    (e.sensitivity.service_level as Exp[]).reduce((acc: Record<string, Exp>, r: Exp) => {
      (acc[r.policy] ??= { key: r.policy, points: [] }).points.push({ x: r.fill_rate, y: r.total_cost, label: `${policyLabel(r.policy)} @ ${fmt.pct(r.service_level, 1)} target` });
      return acc;
    }, {}),
  ).map((s: Exp) => ({ ...s, points: s.points.sort((a: Exp, b: Exp) => a.x - b.x) })) : [];
  const ltRows = e ? [1, 3, 7, 14, 21, 28].map((L) => {
    const row: Record<string, number> = { lead_time_days: L };
    for (const r of e.sensitivity.lead_time_safety_stock as Exp[]) if (r.lead_time_days === L) row[`s${r.lead_time_std_days}`] = r.safety_stock;
    return row;
  }) : [];

  return (
    <>
      <PageHeader eyebrow="Reproducible evidence" title="Research & Evidence"
        description="Every number on this page is read from a stored experiment file produced by scripts/run_benchmark.py. Real historical sales (UCI) and synthetic scenarios are labelled separately."
        actions={id && <>
          <a href={downloadUrl(`/experiments/${id}/export.json`)}><Button variant="outline" size="sm"><Download /> Experiment JSON</Button></a>
          <a href={downloadUrl(`/reports/research-summary.pdf?experiment=${id}`)} data-testid="export-pdf"><Button size="sm"><FileText /> Research summary PDF</Button></a>
        </>} />
      <Card className="mb-6">
        <CardBody className="flex flex-wrap items-end gap-4">
          <div className="w-96 max-w-full">
            <Field label="Experiment" htmlFor="exp">
              <Select id="exp" value={id ?? ""} onChange={(ev) => setId(ev.target.value)}>
                {list.data?.items.map((x) => <option key={x.id} value={x.id}>{x.id} · {x.n_products} products · {fmt.date(x.timestamp)}</option>)}
              </Select>
            </Field>
          </div>
          {m && <p className="text-[12px] text-ink-500">Run {new Date(m.timestamp).toLocaleString("en-GB")} · {m.runtime_seconds}s · seed {m.seed} · dataset version <code>{m.dataset_version}</code></p>}
        </CardBody>
      </Card>
      {exp.loading && <Skeleton className="h-[600px]" />}
      {exp.error && <ErrorState error={exp.error} />}
      {e && (
        <div className="space-y-6">
          <Card>
            <CardHeader title="Key findings" description="Generated by the benchmark script from the tables below — not hand-written claims." />
            <CardBody><ul className="space-y-2 text-[13.5px] leading-relaxed text-ink-700">{(e.findings as string[]).map((f) => <li key={f} className="flex gap-2"><span className="mt-2 size-1.5 shrink-0 rounded-full bg-accent-500" />{f}</li>)}</ul></CardBody>
          </Card>

          <div className="grid gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader title="Dataset & design" />
              <CardBody className="space-y-2 text-[13px] text-ink-600">
                <p><Badge tone="accent">public historical data</Badge> {m.dataset}</p>
                <p><b className="text-ink-800">Products:</b> {m.n_products} · <b className="text-ink-800">Split:</b> {m.data_split}</p>
                <p><b className="text-ink-800">Simulation:</b> {m.simulation_assumptions}</p>
                <p><b className="text-ink-800">Policies:</b> {(m.inventory_policies as string[]).map(policyLabel).join(" · ")}</p>
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Cost assumptions (simulated operational variables)" description="The UCI data contain no inventory, lead-time or cost data." />
              <CardBody>
                <ul className="space-y-1 text-[13px] text-ink-600">{Object.entries(m.cost_assumptions).map(([k, v]) => <li key={k}><span className="font-medium text-ink-800">{k.replace(/_/g, " ")}:</span> {String(v)}</li>)}</ul>
              </CardBody>
            </Card>
          </div>

          <Card>
            <CardHeader title="Forecasting benchmark" description={e.forecasting.design} action={<ExportButton rows={e.forecasting.summary} filename="forecast_benchmark.csv" />} />
            <Table>
              <thead><tr><Th>Model</Th><Th className="text-right">MAE (mean)</Th><Th className="text-right">RMSE (mean)</Th><Th className="text-right">WAPE (pooled)</Th><Th className="text-right">Bias (pooled)</Th><Th className="text-right">MASE (median)</Th><Th className="text-right">Best on # products</Th></tr></thead>
              <tbody>{(e.forecasting.summary as Exp[]).map((r, i) => (
                <tr key={r.model} className={i === 0 ? "bg-accent-50/60" : "hover:bg-ink-50"}>
                  <Td className="font-medium">{r.label}</Td><Td className="tabular text-right">{fmt.num(r.mae, 1)}</Td><Td className="tabular text-right">{fmt.num(r.rmse, 1)}</Td>
                  <Td className="tabular text-right">{fmt.pct(r.wape)}</Td><Td className="tabular text-right">{fmt.signedPct(r.bias)}</Td><Td className="tabular text-right">{fmt.num(r.mase_median, 3)}</Td><Td className="tabular text-right">{r.wins}</Td>
                </tr>))}</tbody>
            </Table>
            <CardBody className="border-t border-ink-100 text-[12.5px] text-ink-600">
              <p className="mb-2 font-medium text-ink-800">WAPE by demand class</p>
              <div className="flex flex-wrap gap-4">{Object.entries(e.forecasting.wape_by_demand_class as Record<string, Record<string, number>>).map(([cls, ms]) => (
                <div key={cls} className="rounded-md bg-ink-50 p-2.5"><p className="mb-1 font-semibold capitalize text-ink-800">{cls}</p>{Object.entries(ms).sort((a, b) => a[1] - b[1]).map(([k, v]) => <p key={k} className="tabular">{k}: {fmt.pct(v)}</p>)}</div>
              ))}</div>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Inventory policy benchmark (historical simulation, real demand)" description={e.policies.design} action={<ExportButton rows={e.policies.summary} filename="policy_benchmark.csv" />} />
            <PolicyTable rows={e.policies.summary} />
            <CardBody className="border-t border-ink-100">
              <CostBreakdownChart rows={(e.policies.summary as Exp[]).map((r) => ({ name: policyShort(r.policy), ordering: r.ordering_cost, holding: r.holding_cost, shortage: r.shortage_cost }))} height={220} />
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Paired statistical tests (per-product total cost)" description="Totals above are dominated by a few high-volume products, so per-product paired comparisons are the primary evidence." />
            <Table>
              <thead><tr><Th>Comparison (A − B)</Th><Th className="text-right">A cheaper on</Th><Th className="text-right">Median Δ cost</Th><Th className="text-right">Median relative Δ</Th><Th className="text-right">Wilcoxon p</Th><Th /></tr></thead>
              <tbody>{(e.policies.paired_tests as Exp[]).map((t) => (
                <tr key={t.comparison} className="hover:bg-ink-50">
                  <Td className="font-medium">{t.comparison.split(" − ").map(policyLabel).join(" − ")}</Td>
                  <Td className="tabular text-right">{t.wins}/{t.n}</Td><Td className="tabular text-right">{fmt.money(t.median_diff, 0, "GBP")}</Td>
                  <Td className="tabular text-right">{fmt.signedPct(t.median_relative_diff)}</Td><Td className="tabular text-right">{t.p_value === null ? "–" : t.p_value < 0.0001 ? t.p_value.toExponential(1) : t.p_value.toFixed(4)}</Td>
                  <Td>{t.p_value !== null && t.p_value < 0.05 ? <Badge tone="ok">p &lt; 0.05</Badge> : <Badge>n.s.</Badge>}</Td>
                </tr>))}</tbody>
            </Table>
          </Card>

          <div className="grid gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader title="Service level vs total cost" description={`Target swept 80%–99% on ${e.sensitivity.service_level_products} products. Lower-right is better.`} action={<ExportButton rows={e.sensitivity.service_level} filename="service_level_sweep.csv" />} />
              <CardBody><FrontierChart series={frontier} /></CardBody>
            </Card>
            <Card>
              <CardHeader title="Lead time & uncertainty → safety stock" description="Analytic: μ = 20/day, σ = 8, 95% CSL. Uncertainty in lead time dominates at long lead times." />
              <CardBody>
                <LinesChart rows={ltRows} x="lead_time_days" xLabel="Lead time (days)" yLabel="Safety stock (units)" xFmt={(v) => `${v}d`} yFmt={(v) => fmt.num(v)}
                  lines={[{ key: "s0", name: "σL = 0", color: "#0b1220" }, { key: "s1", name: "σL = 1 d", color: "#4c6ef5" }, { key: "s2", name: "σL = 2 d", color: "#d97706" }, { key: "s4", name: "σL = 4 d", color: "#c2334d" }]} />
              </CardBody>
            </Card>
          </div>

          <Card>
            <CardHeader title="Robustness: synthetic demand scenarios" description="Mean over seeded replications (SYNTHETIC data). Rows where the forecast-driven policy is not the cheapest are highlighted." action={<ExportButton rows={e.robustness} filename="robustness.csv" />} />
            <Table>
              <thead><tr><Th>Scenario</Th><Th>Variant</Th><Th>Policy</Th><Th className="text-right">Total cost (± sd)</Th><Th className="text-right">Fill rate</Th><Th className="text-right">CSL</Th><Th className="text-right">Stockout days</Th></tr></thead>
              <tbody>
                {(e.robustness as Exp[]).map((r) => {
                  const group = (e.robustness as Exp[]).filter((x) => x.scenario === r.scenario && x.variant === r.variant);
                  const min = Math.min(...group.map((x) => x.total_cost));
                  const fdLoses = r.policy === "forecast_driven" && r.total_cost > min;
                  return (
                    <tr key={r.scenario + r.variant + r.policy} className={fdLoses ? "bg-warn-50" : r.total_cost === min ? "bg-ok-50/60" : ""}>
                      <Td>{r.scenario}</Td><Td className="text-ink-500">{r.variant}</Td><Td>{policyLabel(r.policy)}</Td>
                      <Td className="tabular text-right">{fmt.money(r.total_cost, 0, "GBP")} <span className="text-ink-400">± {fmt.num(r.total_cost_sd)}</span></Td>
                      <Td className="tabular text-right">{fmt.pct(r.fill_rate)}</Td><Td className="tabular text-right">{fmt.pct(r.cycle_service_level)}</Td><Td className="tabular text-right">{fmt.num(r.stockout_days, 1)}</Td>
                    </tr>
                  );
                })}
              </tbody>
            </Table>
          </Card>

          <Card>
            <CardHeader title="Failure cases: where forecast-driven cost most exceeds traditional" description="Products ranked by relative cost increase (forecast-driven SES vs static traditional)." />
            <Table>
              <thead><tr><Th>SKU</Th><Th>Product</Th><Th>Class</Th><Th className="text-right">Zero-demand days</Th><Th className="text-right">Relative cost change</Th><Th className="text-right">Fill rate (FD / trad.)</Th></tr></thead>
              <tbody>{(e.failure_cases as Exp[]).map((f) => (
                <tr key={f.sku}><Td className="font-mono text-[12px]">{f.sku}</Td><Td className="max-w-[240px] truncate">{f.description}</Td><Td>{f.demand_class}</Td>
                  <Td className="tabular text-right">{fmt.pct(f.zero_share)}</Td><Td className={`tabular text-right ${f.relative_cost_change > 0 ? "text-risk-600" : "text-ok-600"}`}>{fmt.signedPct(f.relative_cost_change)}</Td>
                  <Td className="tabular text-right">{fmt.pct(f.fd_fill_rate)} / {fmt.pct(f.trad_fill_rate)}</Td></tr>))}</tbody>
            </Table>
          </Card>

          {e.forecast_accuracy_vs_cost && (
            <Notice title="Does forecast accuracy drive inventory cost?">
              Spearman ρ between each product&apos;s SES WAPE and the relative cost change of the forecast-driven policy: <b className="tabular">{e.forecast_accuracy_vs_cost.rho.toFixed(2)}</b> (p = {e.forecast_accuracy_vs_cost.p.toFixed(3)}, n = {e.forecast_accuracy_vs_cost.n}). Compare the forecast-driven policy with the re-estimated ablation in the paired tests to separate “better forecasts” from “more frequent re-estimation”.
            </Notice>
          )}

          <div className="grid gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader title="Limitations" />
              <CardBody><ul className="list-disc space-y-1.5 pl-4 text-[13px] leading-relaxed text-ink-600">{(e.limitations as string[]).map((l) => <li key={l}>{l}</li>)}</ul></CardBody>
            </Card>
            <Card>
              <CardHeader title="Reproducibility" />
              <CardBody className="space-y-2 text-[13px] text-ink-600">
                <p>Command: <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-[12px]">{m.command}</code></p>
                <p>Seed <b>{m.seed}</b> · dataset version <code>{m.dataset_version}</code> (SHA-256 prefix of the processed daily series)</p>
                <p>Software: {m.software}</p>
                <p>Forecast models: {(m.forecasting_models as string[]).join(", ")}</p>
                <p>Raw per-product results are included in the JSON export (forecasting.per_product, policies.per_product).</p>
              </CardBody>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}
