"use client";

import { Download, Play, Scale } from "lucide-react";
import { useState } from "react";
import { ErrorHistogram, ExportButton, ForecastChart } from "@/components/charts";
import { ProductPicker, useProducts } from "@/components/ProductPicker";
import { Badge, Button, Card, CardBody, CardHeader, Empty, ErrorState, Field, Notice, PageHeader, Select, Skeleton, Table, Td, Th } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { api, ApiError, downloadUrl } from "@/lib/api";
import { fmt } from "@/lib/format";
import type { CompareRow, ForecastResult, Metrics } from "@/types";

interface ModelInfo { name: string; label: string; description: string; family: string; features: string[] }

const HORIZONS = [7, 30, 90];

function MetricRow({ name, m, highlight }: { name: string; m: Metrics | CompareRow; highlight?: boolean }) {
  return (
    <tr className={highlight ? "bg-accent-50/60" : "hover:bg-ink-50"}>
      <Td className="font-medium">{name}</Td>
      <Td className="tabular text-right">{fmt.num(m.mae ?? null, 2)}</Td>
      <Td className="tabular text-right">{fmt.num(m.rmse ?? null, 2)}</Td>
      <Td className="tabular text-right">{fmt.pct(m.wape ?? null)}</Td>
      <Td className="tabular text-right">{fmt.signedPct(m.bias ?? null)}</Td>
      <Td className="tabular text-right">{fmt.num(m.mase ?? null, 3)}</Td>
    </tr>
  );
}

export default function ForecastingPage() {
  const products = useProducts();
  const models = useApi<{ items: ModelInfo[]; max_horizon: number }>("/forecasting/models");
  const [pid, setPid] = useState<number | null>(null);
  const [model, setModel] = useState("ses");
  const [horizon, setHorizon] = useState(30);
  const [custom, setCustom] = useState("");
  const [res, setRes] = useState<ForecastResult | null>(null);
  const [cmp, setCmp] = useState<CompareRow[] | null>(null);
  const [busy, setBusy] = useState<"run" | "cmp" | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);

  const h = custom ? Number(custom) : horizon;
  const run = async () => {
    if (!pid) return;
    setBusy("run"); setErr(null);
    try { setRes(await api<ForecastResult>("/forecasting/run", { method: "POST", json: { product_id: pid, model, horizon: h } })); }
    catch (e) { setErr(e as ApiError); } finally { setBusy(null); }
  };
  const compare = async () => {
    if (!pid) return;
    setBusy("cmp"); setErr(null);
    try { setCmp((await api<{ items: CompareRow[] }>("/forecasting/compare", { method: "POST", json: { product_id: pid, horizon: h } })).items); }
    catch (e) { setErr(e as ApiError); } finally { setBusy(null); }
  };

  if (products.error) return <ErrorState error={products.error} onRetry={products.reload} />;
  if (products.data && products.data.total === 0) return <Empty title="No products">Load a dataset in Data Management first.</Empty>;
  const info = models.data?.items.find((m) => m.name === (res?.model ?? model));
  const okCmp = cmp?.filter((r) => r.status === "ok") ?? [];
  const bestMae = okCmp.length ? Math.min(...okCmp.map((r) => r.mae ?? Infinity)) : null;

  return (
    <>
      <PageHeader eyebrow="Forecasting engine" title="Demand Forecasting" description="Seven models evaluated by expanding-window rolling-origin backtests on identical folds. Intervals are empirical (backtest residual quantiles) and their coverage is checked on a held-out fold." />
      <Card>
        <CardBody className="grid gap-4 md:grid-cols-2 xl:grid-cols-[2.4fr_1.7fr_0.9fr_0.7fr_auto] md:items-end">
          <Field label="Product" htmlFor="product"><ProductPicker value={pid} onChange={(v) => { setPid(v); setRes(null); setCmp(null); }} products={products.data?.items} /></Field>
          <Field label="Model" htmlFor="model">
            <Select id="model" value={model} onChange={(e) => setModel(e.target.value)}>
              <option value="auto">Auto (lowest backtest MAE)</option>
              {models.data?.items.map((m) => <option key={m.name} value={m.name}>{m.label}</option>)}
            </Select>
          </Field>
          <Field label="Horizon" htmlFor="horizon">
            <Select id="horizon" value={custom ? "custom" : horizon} onChange={(e) => { if (e.target.value === "custom") setCustom("60"); else { setCustom(""); setHorizon(Number(e.target.value)); } }}>
              {HORIZONS.map((x) => <option key={x} value={x}>{x} days</option>)}
              <option value="custom">Custom…</option>
            </Select>
          </Field>
          {custom ? (
            <Field label={`Days (1–${models.data?.max_horizon ?? 180})`} htmlFor="custom-h">
              <input id="custom-h" type="number" min={1} max={models.data?.max_horizon ?? 180} value={custom} onChange={(e) => setCustom(e.target.value)} className="h-9 w-full rounded-md border border-ink-200 px-2 text-sm" />
            </Field>
          ) : <div className="hidden md:block" />}
          <div className="flex gap-2">
            <Button onClick={run} loading={busy === "run"} disabled={!pid || !h || h < 1 || h > 180} data-testid="run-forecast"><Play /> Run forecast</Button>
            <Button variant="outline" onClick={compare} loading={busy === "cmp"} disabled={!pid}><Scale /> Compare models</Button>
          </div>
        </CardBody>
      </Card>

      {err && <div className="mt-4"><ErrorState error={err} /></div>}
      {busy === "run" && !res && <Skeleton className="mt-6 h-[380px]" />}

      {res && (
        <div className="mt-6 space-y-6">
          {res.warnings.map((w) => <Notice key={w} tone="warn">{w}</Notice>)}
          <Card>
            <CardHeader title={<>Actual vs forecast · <span className="font-mono text-[13px] text-ink-500">{res.product.sku}</span></>}
              description={`${res.model_label} · trained on ${fmt.date(res.training_period.start)} – ${fmt.date(res.training_period.end)} (${res.training_period.days} days) · ${res.evaluation?.scheme ?? "no backtest"}`}
              action={<>
                <a href={downloadUrl(`/forecasting/runs/${res.run_id}/export.csv`)}><Button variant="outline" size="sm"><Download /> Forecast CSV</Button></a>
                <ExportButton rows={res.backtest} filename={`backtest_${res.product.sku}.csv`} />
              </>} />
            <CardBody><ForecastChart data={res} /></CardBody>
          </Card>

          <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
            <Card>
              <CardHeader title="Backtest accuracy vs baselines" description={res.evaluation ? `Evaluation window ${fmt.date(res.evaluation.start)} – ${fmt.date(res.evaluation.end)}; same folds for every row.` : undefined} />
              {res.evaluation ? (
                <Table>
                  <thead><tr><Th>Model</Th><Th className="text-right">MAE</Th><Th className="text-right">RMSE</Th><Th className="text-right">WAPE</Th><Th className="text-right">Bias</Th><Th className="text-right">MASE</Th></tr></thead>
                  <tbody>
                    <MetricRow name={`${res.model_label} (selected)`} m={res.evaluation.metrics} highlight />
                    {Object.entries(res.evaluation.baselines).map(([k, m]) => <MetricRow key={k} name={k === "naive" ? "Naive baseline" : "Seasonal naive baseline"} m={m} />)}
                  </tbody>
                </Table>
              ) : <CardBody className="text-[13px] text-ink-500">Not enough history for a backtest.</CardBody>}
              <CardBody className="border-t border-ink-100 text-[12px] leading-relaxed text-ink-500">
                WAPE = Σ|y−ŷ|/Σy. Bias = Σ(ŷ−y)/Σy (positive = over-forecast). MASE &lt; 1 beats an in-sample seasonal-naive forecast. MAPE is not reported because it is undefined on zero-demand days.
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Forecast error distribution" description="Backtest errors (actual − forecast)." action={res.evaluation && <ExportButton rows={res.evaluation.error_distribution.map((e) => ({ error: e }))} filename="errors.csv" />} />
              <CardBody>
                {res.evaluation && <ErrorHistogram errors={res.evaluation.error_distribution} />}
                {res.evaluation?.calibration && (
                  <div className="mt-3 rounded-md bg-ink-50 p-3 text-[12.5px] text-ink-600">
                    <p className="font-medium text-ink-800">Interval calibration</p>
                    {res.evaluation.calibration.empirical === null ? <p>{res.evaluation.calibration.note}</p> : (
                      <p>Nominal {fmt.pct(res.evaluation.calibration.nominal, 0)} · observed coverage on the held-out last fold <b className="tabular">{fmt.pct(res.evaluation.calibration.empirical)}</b> ({res.evaluation.calibration.n_eval_points} days). {Math.abs((res.evaluation.calibration.empirical ?? 0) - res.evaluation.calibration.nominal) > 0.1 ? "Coverage deviates by more than 10 pp — treat the band as indicative." : "Coverage is close to nominal."}</p>
                    )}
                  </div>
                )}
              </CardBody>
            </Card>
          </div>

          <Card>
            <CardHeader title="Model explanation" />
            <CardBody className="grid gap-4 text-[13px] leading-relaxed text-ink-600 md:grid-cols-2">
              <div>
                <p className="font-medium text-ink-900">{info?.label}</p>
                <p className="mt-1">{info?.description}</p>
                {info?.features.length ? <p className="mt-2 text-[12px]">Features: {info.features.map((f) => <code key={f} className="mr-1 rounded bg-ink-100 px-1 py-0.5 font-mono text-[11px]">{f}</code>)}</p> : null}
              </div>
              <div>
                <p className="font-medium text-ink-900">Leakage control</p>
                <p className="mt-1">Every backtest fold trains only on data before its origin. ML features at day t use values strictly before t; multi-step forecasts are recursive, so future actuals are never used.</p>
                <p className="mt-2 text-[12px]">{res.interval_method}</p>
              </div>
            </CardBody>
          </Card>
        </div>
      )}

      {cmp && (
        <Card className="mt-6">
          <CardHeader title={`Model comparison · ${h}-day horizon`} description="Rolling-origin backtest, 4 expanding-window folds, identical for every model. Lowest MAE highlighted." action={<ExportButton rows={cmp as unknown as Record<string, unknown>[]} filename="model_comparison.csv" />} />
          <Table>
            <thead><tr><Th>Model</Th><Th className="text-right">MAE</Th><Th className="text-right">RMSE</Th><Th className="text-right">WAPE</Th><Th className="text-right">Bias</Th><Th className="text-right">MASE</Th></tr></thead>
            <tbody>
              {cmp.map((r) => r.status === "ok"
                ? <MetricRow key={r.model} name={r.label} m={r} highlight={r.mae === bestMae} />
                : <tr key={r.model}><Td>{r.label}</Td><Td colSpan={5} className="text-ink-500"><Badge>skipped</Badge> {r.reason}</Td></tr>)}
            </tbody>
          </Table>
        </Card>
      )}
    </>
  );
}
