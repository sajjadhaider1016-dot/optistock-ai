"use client";

import { Download } from "lucide-react";
import { useMemo } from "react";
import {
  Area, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis,
} from "recharts";
import { downloadCsv } from "@/lib/api";
import { fmt, policyColor, policyLabel, policyShort } from "@/lib/format";
import type { ForecastResult, PolicyResult } from "@/types";

const GRID = "#eef1f5";
// Axis line colour only: passing `stroke` to <XAxis> also outlines the tick text (washed-out labels).
const AXIS = { axisLine: { stroke: "#cbd5e1" }, tickLine: false } as const;

export function ExportButton({ rows, filename }: { rows: Record<string, unknown>[]; filename: string }) {
  return (
    <button onClick={() => downloadCsv(rows, filename)} disabled={!rows.length} className="inline-flex items-center gap-1 rounded px-2 py-1 text-[12px] font-medium text-ink-500 hover:bg-ink-100 hover:text-ink-800 disabled:opacity-40" title="Download chart data as CSV">
      <Download className="size-3.5" aria-hidden /> Data
    </button>
  );
}

function TipBox({ active, payload, label, labelFmt, valueFmt }: {
  active?: boolean; payload?: { name: string; value: number | number[]; color: string; dataKey: string }[]; label?: string | number;
  labelFmt?: (l: string | number) => string; valueFmt?: (v: number, key: string) => string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-ink-200 bg-white px-3 py-2 text-[12px] shadow-lg">
      <p className="mb-1 font-semibold text-ink-800">{labelFmt && label !== undefined ? labelFmt(label) : label}</p>
      {payload.filter((p) => p.value !== null && p.value !== undefined).map((p) => (
        <p key={p.dataKey} className="tabular flex items-center justify-between gap-4 text-ink-600">
          <span className="flex items-center gap-1.5"><span className="inline-block size-2 rounded-full" style={{ background: p.color }} />{p.name}</span>
          <span className="font-medium text-ink-900">
            {Array.isArray(p.value) ? `${fmt.num(p.value[0], 1)} – ${fmt.num(p.value[1], 1)}` : valueFmt ? valueFmt(p.value, p.dataKey) : fmt.num(p.value, 1)}
          </span>
        </p>
      ))}
    </div>
  );
}

/* --------------------------------------------------------------- forecast */
export function ForecastChart({ data, showHistoryDays = 150, height = 340 }: { data: ForecastResult; showHistoryDays?: number; height?: number }) {
  const rows = useMemo(() => {
    const map = new Map<string, Record<string, number | string | null | number[]>>();
    const hist = data.history.slice(-showHistoryDays);
    for (const h of hist) map.set(h.date, { date: h.date, actual: h.quantity });
    for (const b of data.backtest) {
      const r = map.get(b.date);
      if (r) r.backtest = b.forecast;
    }
    for (const f of data.forecast) {
      map.set(f.date, { date: f.date, forecast: f.point, band: f.lower !== null && f.upper !== null ? [f.lower, f.upper] : null });
    }
    return Array.from(map.values()).sort((a, b) => String(a.date).localeCompare(String(b.date)));
  }, [data, showHistoryDays]);
  const cutoff = data.training_period.end;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={rows} margin={{ top: 8, right: 12, bottom: 4, left: 14 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="date" {...AXIS} tickFormatter={fmt.shortDate} minTickGap={40} />
        <YAxis {...AXIS} width={64} tickFormatter={(v) => fmt.num(v)} label={{ value: "Units / day", angle: -90, position: "insideLeft", offset: 4, style: { fontSize: 11, fill: "#64748b", textAnchor: "middle" } }} />
        <Tooltip content={<TipBox labelFmt={(l) => fmt.date(String(l))} />} />
        <Legend verticalAlign="top" height={28} iconType="plainline" />
        <Area dataKey="band" name={`${Math.round(data.interval_level * 100)}% empirical interval`} stroke="none" fill="#4c6ef5" fillOpacity={0.14} isAnimationActive={false} />
        <Line dataKey="actual" name="Actual demand" stroke="#334155" strokeWidth={1.2} dot={false} isAnimationActive={false} />
        <Line dataKey="backtest" name="Backtest forecast (held-out)" stroke="#d97706" strokeWidth={1.4} strokeDasharray="4 3" dot={false} isAnimationActive={false} connectNulls={false} />
        <Line dataKey="forecast" name={`Forecast · ${data.model_label}`} stroke="#3654d8" strokeWidth={2} dot={false} isAnimationActive={false} />
        <ReferenceLine x={cutoff} stroke="#94a3b8" strokeDasharray="2 2" label={{ value: "forecast origin", position: "insideTopRight", fontSize: 10, fill: "#64748b" }} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function ErrorHistogram({ errors, height = 220 }: { errors: number[]; height?: number }) {
  const bins = useMemo(() => {
    if (!errors.length) return [];
    const sorted = [...errors].sort((a, b) => a - b);
    const lo = sorted[Math.floor(0.01 * (sorted.length - 1))];
    const hi = sorted[Math.ceil(0.99 * (sorted.length - 1))];
    const n = 24;
    const w = (hi - lo) / n || 1;
    const out = Array.from({ length: n }, (_, i) => ({ x0: lo + i * w, mid: lo + (i + 0.5) * w, count: 0 }));
    for (const e of errors) {
      const i = Math.min(n - 1, Math.max(0, Math.floor((e - lo) / w)));
      out[i].count += 1;
    }
    return out;
  }, [errors]);
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={bins} margin={{ top: 8, right: 8, bottom: 16, left: 0 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="mid" {...AXIS} tickFormatter={(v) => fmt.num(v)} label={{ value: "Error = actual − forecast (units)", position: "insideBottom", offset: -10, style: { fontSize: 11, fill: "#64748b" } }} />
        <YAxis {...AXIS} width={36} allowDecimals={false} />
        <Tooltip content={<TipBox labelFmt={(l) => `error ≈ ${fmt.num(Number(l), 1)}`} />} />
        <ReferenceLine x={bins.reduce((b, x) => (Math.abs(x.mid) < Math.abs(b) ? x.mid : b), Infinity)} stroke="#c2334d" strokeDasharray="3 3" />
        <Bar dataKey="count" name="Days" fill="#748ffc" radius={[2, 2, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/* --------------------------------------------------------------- inventory */
export function TrajectoryChart({ policy, height = 300 }: { policy: PolicyResult; height?: number }) {
  const rows = policy.trajectory.map((t) => ({
    date: t.date, on_hand: t.on_hand_end, rop: t.reorder_point, demand: t.demand,
    order: t.order_qty > 0 ? t.on_hand_end : null, stockout: t.unmet > 0 ? 0 : null, unmet: t.unmet, order_qty: t.order_qty,
  }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={rows} margin={{ top: 8, right: 12, bottom: 4, left: 14 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="date" {...AXIS} tickFormatter={fmt.shortDate} minTickGap={40} />
        <YAxis {...AXIS} width={64} tickFormatter={(v) => fmt.num(v)} label={{ value: "Units", angle: -90, position: "insideLeft", offset: 4, style: { fontSize: 11, fill: "#64748b", textAnchor: "middle" } }} />
        <Tooltip content={<TipBox labelFmt={(l) => fmt.date(String(l))} />} />
        <Legend verticalAlign="top" height={28} />
        <Area dataKey="on_hand" name="On-hand (end of day)" type="stepAfter" stroke={policyColor(policy.policy)} fill={policyColor(policy.policy)} fillOpacity={0.12} strokeWidth={1.5} isAnimationActive={false} />
        <Line dataKey="demand" name="Demand" stroke="#94a3b8" strokeWidth={1} dot={false} isAnimationActive={false} />
        <Line dataKey="rop" name="Reorder point" stroke="#d97706" strokeDasharray="5 3" strokeWidth={1.4} dot={false} isAnimationActive={false} type="stepAfter" />
        <Scatter dataKey="order" name="Purchase order placed" fill="#0f8a5f" shape="triangle" isAnimationActive={false} />
        <Scatter dataKey="stockout" name="Stockout day" fill="#c2334d" shape="cross" isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function CostBreakdownChart({ rows, height = 260 }: { rows: { name: string; ordering: number; holding: number; shortage: number }[]; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} margin={{ top: 8, right: 12, bottom: 4, left: 0 }} layout="vertical">
        <CartesianGrid stroke={GRID} horizontal={false} />
        <XAxis type="number" {...AXIS} tickFormatter={(v) => fmt.num(v)} />
        <YAxis type="category" dataKey="name" {...AXIS} width={150} tick={{ fontSize: 11 }} />
        <Tooltip content={<TipBox valueFmt={(v) => fmt.money(v, 0)} />} />
        <Legend verticalAlign="top" height={28} />
        <Bar dataKey="ordering" name="Ordering" stackId="c" fill="#334155" isAnimationActive={false} />
        <Bar dataKey="holding" name="Holding" stackId="c" fill="#4c6ef5" isAnimationActive={false} />
        <Bar dataKey="shortage" name="Shortage (lost margin)" stackId="c" fill="#d97706" radius={[0, 3, 3, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function PolicyMetricBars({ policies, metric, label, format, height = 200 }: { policies: { policy: string; value: number }[]; metric: string; label: string; format: (v: number) => string; height?: number }) {
  const rows = policies.map((p) => ({ name: policyShort(p.policy), value: p.value, key: p.policy }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} margin={{ top: 16, right: 12, bottom: 4, left: 0 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="name" {...AXIS} tick={{ fontSize: 10 }} interval={0} angle={-30} textAnchor="end" height={54} />
        <YAxis {...AXIS} width={52} tickFormatter={format} domain={metric.includes("rate") || metric.includes("level") ? [0, 1] : [0, "auto"]} />
        <Tooltip content={<TipBox valueFmt={(v) => format(v)} />} />
        <Bar dataKey="value" name={label} isAnimationActive={false} radius={[3, 3, 0, 0]}
          shape={(props: unknown) => {
            const p = props as { x: number; y: number; width: number; height: number; payload: { key: string } };
            return <rect x={p.x} y={p.y} width={p.width} height={p.height} rx={3} fill={policyColor(p.payload.key)} />;
          }} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function LinesChart({ rows, x, lines, xLabel, yLabel, xFmt, yFmt, height = 260, refX }: {
  rows: Record<string, number | string | null>[]; x: string; lines: { key: string; name: string; color: string; dashed?: boolean }[];
  xLabel: string; yLabel: string; xFmt?: (v: number) => string; yFmt?: (v: number) => string; height?: number; refX?: number;
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={rows} margin={{ top: 8, right: 16, bottom: 18, left: 4 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey={x} type="number" domain={["dataMin", "dataMax"]} {...AXIS} tickFormatter={xFmt} label={{ value: xLabel, position: "insideBottom", offset: -10, style: { fontSize: 11, fill: "#64748b" } }} />
        <YAxis {...AXIS} width={60} tickFormatter={yFmt} label={{ value: yLabel, angle: -90, position: "insideLeft", offset: 0, style: { fontSize: 11, fill: "#64748b" } }} />
        <Tooltip content={<TipBox labelFmt={(l) => (xFmt ? xFmt(Number(l)) : String(l))} valueFmt={(v) => (yFmt ? yFmt(v) : fmt.num(v, 1))} />} />
        <Legend verticalAlign="top" height={28} iconType="plainline" />
        {refX !== undefined && <ReferenceLine x={refX} stroke="#94a3b8" strokeDasharray="3 3" label={{ value: "current", fontSize: 10, fill: "#64748b", position: "top" }} />}
        {lines.map((l) => (
          <Line key={l.key} dataKey={l.key} name={l.name} stroke={l.color} strokeWidth={1.8} strokeDasharray={l.dashed ? "5 3" : undefined} dot={{ r: 2.5 }} isAnimationActive={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

export function TornadoChart({ rows, height = 240 }: { rows: { parameter: string; low: number; high: number }[]; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} layout="vertical" margin={{ top: 8, right: 16, bottom: 4, left: 4 }} stackOffset="sign">
        <CartesianGrid stroke={GRID} horizontal={false} />
        <XAxis type="number" {...AXIS} tickFormatter={(v) => fmt.num(v)} />
        <YAxis type="category" dataKey="parameter" {...AXIS} width={110} tick={{ fontSize: 11 }} />
        <Tooltip content={<TipBox valueFmt={(v) => (v > 0 ? "+" : "") + fmt.money(v, 0)} />} />
        <Legend verticalAlign="top" height={28} />
        <ReferenceLine x={0} stroke="#64748b" />
        <Bar dataKey="low" name="Parameter −25%" fill="#748ffc" stackId="t" isAnimationActive={false} />
        <Bar dataKey="high" name="Parameter +25%" fill="#d97706" stackId="u" isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function RankingChart({ rows, height = 360 }: { rows: { label: string; value: number }[]; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 4 }}>
        <CartesianGrid stroke={GRID} horizontal={false} />
        <XAxis type="number" {...AXIS} tickFormatter={(v) => fmt.num(v)} />
        <YAxis type="category" dataKey="label" {...AXIS} width={190} tick={{ fontSize: 10.5 }} interval={0} />
        <Tooltip content={<TipBox valueFmt={(v) => `${fmt.num(v)} units`} />} />
        <Bar dataKey="value" name="Units sold (cleaned)" fill="#3654d8" radius={[0, 3, 3, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function FrontierChart({ series, height = 280 }: { series: { key: string; points: { x: number; y: number; label: string }[] }[]; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart margin={{ top: 8, right: 16, bottom: 18, left: 4 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="x" type="number" domain={["auto", "auto"]} {...AXIS} tickFormatter={(v) => fmt.pct(v, 0)} allowDuplicatedCategory={false} label={{ value: "Achieved fill rate (simulated)", position: "insideBottom", offset: -10, style: { fontSize: 11, fill: "#64748b" } }} />
        <YAxis dataKey="y" {...AXIS} width={64} tickFormatter={(v) => fmt.num(v)} label={{ value: "Total cost (£, UCI benchmark)", angle: -90, position: "insideLeft", offset: 0, style: { fontSize: 11, fill: "#64748b" } }} />
        <Tooltip content={({ active, payload }) => {
          if (!active || !payload?.length) return null;
          const p = payload[0].payload as { x: number; y: number; label: string };
          return <div className="rounded-md border border-ink-200 bg-white px-3 py-2 text-[12px] shadow-lg"><p className="font-semibold">{p.label}</p><p>fill rate {fmt.pct(p.x)} · cost {fmt.money(p.y, 0, "GBP")}</p></div>;
        }} />
        <Legend verticalAlign="top" height={28} />
        {series.map((s) => (
          <Line key={s.key} data={s.points} dataKey="y" name={policyLabel(s.key)} stroke={policyColor(s.key)} strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
