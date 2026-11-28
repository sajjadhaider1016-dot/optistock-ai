"use client";

import { ArrowRight, BarChart3, Boxes, Database, FlaskConical, LineChart, ShieldCheck, Sigma, Workflow } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Logo } from "@/components/Logo";
import { Badge, buttonVariants, Slider } from "@/components/ui";
import { fmt, policyLabel } from "@/lib/format";
import { policy } from "@/lib/inventoryMath";
import { cn } from "@/lib/utils";

/* eslint-disable @typescript-eslint/no-explicit-any */

function Calculator() {
  const [mu, setMu] = useState(40);
  const [sigma, setSigma] = useState(15);
  const [L, setL] = useState(7);
  const [sigmaL, setSigmaL] = useState(2);
  const [sl, setSl] = useState(0.95);
  const [S, setS] = useState(2000);
  const [H, setH] = useState(60);
  const r = useMemo(() => policy({ mu, sigma, L, sigmaL, sl, S, H, p: 2 }), [mu, sigma, L, sigmaL, sl, S, H]);
  return (
    <div className="rounded-xl border border-white/10 bg-ink-850/80 p-5 shadow-2xl shadow-black/30 backdrop-blur" aria-label="Interactive inventory calculator">
      <div className="mb-4 flex items-center justify-between">
        <p className="text-[13px] font-semibold text-white">Live (s, Q) calculator</p>
        <Badge tone="dark">runs in your browser</Badge>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 [&_label]:text-ink-300 [&_span.tabular]:text-white">
        <Slider id="c-mu" label="Mean daily demand μ" value={mu} min={1} max={200} step={1} onChange={setMu} />
        <Slider id="c-sd" label="Daily demand σ" value={sigma} min={0} max={100} step={1} onChange={setSigma} />
        <Slider id="c-L" label="Lead time L (days)" value={L} min={1} max={30} step={1} onChange={setL} />
        <Slider id="c-sL" label="Lead-time σL (days)" value={sigmaL} min={0} max={8} step={0.5} onChange={setSigmaL} />
        <Slider id="c-sl" label="Cycle service level" value={sl} min={0.8} max={0.995} step={0.005} onChange={setSl} format={(v) => fmt.pct(v, 1)} />
        <Slider id="c-S" label="Ordering cost S (Rs/order)" value={S} min={100} max={20000} step={100} onChange={setS} format={(v) => fmt.money(v, 0, "PKR")} />
        <Slider id="c-H" label="Holding cost H (Rs/unit/yr)" value={H} min={5} max={500} step={5} onChange={setH} format={(v) => fmt.money(v, 0, "PKR")} />
      </div>
      <div className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {[["Safety stock", fmt.num(r.ss)], ["Reorder point", fmt.num(r.rop)], ["EOQ", fmt.num(r.Q)], ["Fill rate", fmt.pct(r.fill)]].map(([k, v]) => (
          <div key={k} className="rounded-md bg-white/5 px-3 py-2.5">
            <p className="text-[11px] uppercase tracking-wide text-ink-400">{k}</p>
            <p className="tabular mt-0.5 text-[18px] font-semibold text-white" data-testid={`calc-${k}`}>{v}</p>
          </div>
        ))}
      </div>
      <p className="mt-3 font-mono text-[11px] leading-5 text-ink-400">
        z = Φ⁻¹({fmt.pct(sl, 1)}) = {r.z.toFixed(3)} · SS = z·√(Lσ² + μ²σL²) · ROP = μL + SS · Q = √(2·365μ·S/H)
      </p>
    </div>
  );
}

const CAPS = [
  { icon: Database, title: "Transparent data pipeline", body: "CSV/Excel ingestion, column mapping, and a record-level quality report: cancellations, reversals, duplicates and invalid prices are flagged, never silently dropped." },
  { icon: LineChart, title: "Seven forecasting models", body: "Naive, seasonal naive, moving average, exponential smoothing, Croston-SBA, random forest and gradient boosting — compared on identical rolling-origin folds." },
  { icon: Boxes, title: "Inventory mathematics", body: "EOQ, reorder points and distribution-free safety stock (block bootstrap with lead-time uncertainty and review undershoot), MOQ / pack-size / budget-aware order quantities, each explained." },
  { icon: Sigma, title: "Constrained optimization", body: "A mixed-integer program allocates a purchasing budget and storage capacity across products, solved with HiGHS via SciPy." },
  { icon: Workflow, title: "Historical policy simulator", body: "Day-by-day replay with lead times, lost sales or backorders, comparing baseline, static EOQ/ROP, a re-estimation ablation and a forecast-driven policy on identical demand." },
  { icon: FlaskConical, title: "Reproducible evidence", body: "A seeded benchmark writes every metric to JSON; the app, notebook and PDF report read the same files." },
];

const PIPE = [
  ["Sales history", "daily demand yₜ, zero days kept"],
  ["Forecast", "ŷₜ₊ₖ, backtest errors eₜ"],
  ["Uncertainty", "σₑ from held-out errors"],
  ["Policy", "SS, ROP, EOQ"],
  ["Constraints", "MILP: budget, space, MOQ"],
  ["Simulation", "cost & service, identical demand"],
];

function Evidence() {
  const [exp, setExp] = useState<any>(null);
  const [q, setQ] = useState<any>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    fetch("/api/v1/experiments").then((r) => r.json()).then(async (l) => {
      const b = l.items?.find((x: any) => x.kind === "benchmark");
      if (!b) { setFailed(true); return; }
      setExp(await fetch(`/api/v1/experiments/${b.id}`).then((r) => r.json()));
    }).catch(() => setFailed(true));
    fetch("/api/v1/datasets/public/uci-quality").then((r) => (r.ok ? r.json() : null)).then(setQ).catch(() => {});
  }, []);
  const KEY_TESTS = ["traditional − traditional|normal", "forecast_driven[ses] − traditional", "forecast_driven[ses] − baseline"];
  const allTests: any[] = exp?.policies?.paired_tests ?? [];
  const tests = KEY_TESTS.map((k) => allTests.find((t) => t.comparison === k)).filter(Boolean);
  const pol = (exp?.policies?.summary ?? []).filter((r: any) => !String(r.policy).includes("gradient"));
  return (
    <div className="grid gap-8 lg:grid-cols-[1fr_1.2fr]">
      <div>
        <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-accent-600">Dataset transparency</p>
        <h3 className="mt-2 text-[22px] font-semibold tracking-tight text-ink-900">Real sales, documented assumptions</h3>
        <p className="mt-3 text-[14px] leading-relaxed text-ink-600">
          Demand comes from the public <a className="text-accent-600 hover:underline" href="https://archive.ics.uci.edu/dataset/352/online+retail" target="_blank" rel="noreferrer">UCI Online Retail</a> dataset (Chen, 2015; CC BY 4.0): real UK e-commerce transactions. It has no stock levels, lead times or costs, so those are stated assumptions, and simulated costs are <em>not</em> retailer savings.
        </p>
        {q && (
          <dl className="mt-5 grid grid-cols-2 gap-3 text-[13px]">
            {[["Transactions", fmt.num(q.rows_total)], ["Used after cleaning", fmt.num(q.rows_used)], ["Period", q.date_range ? `${fmt.date(q.date_range.start)} – ${fmt.date(q.date_range.end)}` : "–"], ["Products (all)", fmt.num(q.products)]].map(([k, v]) => (
              <div key={k} className="rounded-md border border-ink-200 bg-white p-3"><dt className="text-[11px] uppercase tracking-wide text-ink-500">{k}</dt><dd className="tabular mt-1 font-semibold text-ink-900">{v}</dd></div>
            ))}
          </dl>
        )}
        {q && <p className="mt-3 text-[12px] text-ink-500">Flagged: {Object.entries(q.flag_counts as Record<string, number>).filter(([k]) => k !== "ok").map(([k, v]) => `${k.replace(/_/g, " ")} ${fmt.num(v)}`).join(" · ")}</p>}
      </div>
      <div className="rounded-xl border border-ink-200 bg-white p-6">
        <div className="flex items-center justify-between">
          <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-ink-500">Latest benchmark · read live from the experiment file</p>
          {exp && <Badge tone="accent">{exp.meta.n_products} products · seed {exp.meta.seed}</Badge>}
        </div>
        {failed && <p className="mt-4 text-[13px] text-ink-500">Benchmark results are unavailable (API offline or no experiment recorded).</p>}
        {!exp && !failed && <p className="mt-4 text-[13px] text-ink-500">Loading…</p>}
        {exp && (
          <>
            <table className="mt-4 w-full text-[13px]">
              <thead><tr className="text-left text-[11px] uppercase tracking-wide text-ink-500"><th className="py-1.5">Policy (historical simulation)</th><th className="text-right">Cycle service</th><th className="text-right">Fill rate</th><th className="text-right">Stockout days</th></tr></thead>
              <tbody>{pol.map((r: any) => <tr key={r.policy} className={`border-t border-ink-100 ${String(r.policy).endsWith("|normal") ? "text-ink-400" : ""}`}><td className="py-1.5">{policyLabel(r.policy)}</td><td className="tabular text-right">{fmt.pct(r.cycle_service_level)}</td><td className="tabular text-right">{fmt.pct(r.fill_rate)}</td><td className="tabular text-right">{fmt.num(r.stockout_days, 1)}</td></tr>)}</tbody>
            </table>
            <ul className="mt-4 space-y-1.5 text-[12.5px] text-ink-600">
              {tests.map((t: any) => (
                <li key={t.comparison}>{t.comparison.split(" − ").map(policyLabel).join(" vs ")}: cheaper on {t.wins}/{t.n} products, median {fmt.signedPct(t.median_relative_diff)} (Wilcoxon p = {t.p_value === null ? "–" : t.p_value < 0.001 ? t.p_value.toExponential(1) : t.p_value.toFixed(3)})</li>
              ))}
            </ul>
            <p className="mt-3 text-[11.5px] text-ink-400">Simulated under stated cost assumptions; see Research & Evidence for forecasting accuracy, robustness and failure cases.</p>
          </>
        )}
      </div>
    </div>
  );
}

function ResultsBand() {
  const [exp, setExp] = useState<any>(null);
  const [q, setQ] = useState<any>(null);
  useEffect(() => {
    fetch("/api/v1/experiments").then((r) => r.json()).then(async (l) => {
      const b = l.items?.find((x: any) => x.kind === "benchmark");
      if (b) setExp(await fetch(`/api/v1/experiments/${b.id}`).then((r) => r.json()));
    }).catch(() => {});
    fetch("/api/v1/datasets/public/uci-quality").then((r) => (r.ok ? r.json() : null)).then(setQ).catch(() => {});
  }, []);
  const rows: any[] = exp?.policies?.summary ?? [];
  const n = rows.find((r) => r.policy === "traditional|normal");
  const e = rows.find((r) => r.policy === "traditional");
  const items = [
    { v: n && e ? `${fmt.pct(n.cycle_service_level, 1)} → ${fmt.pct(e.cycle_service_level, 1)}` : "–", l: "service achieved vs 95% target, textbook → our safety stock" },
    { v: n && e ? fmt.signedPct(e.total_cost / n.total_cost - 1, 1) : "–", l: "simulated inventory cost, same policy and demand" },
    { v: q ? fmt.num(q.rows_total) : "–", l: "real transactions cleaned, every exclusion counted" },
    { v: exp ? `${exp.meta.n_products} SKUs` : "–", l: "benchmarked with paired tests, seed-reproducible" },
  ];
  return (
    <section aria-label="Results" className="border-b border-ink-200 bg-white">
      <div className="mx-auto grid max-w-6xl grid-cols-2 divide-ink-200 px-5 py-8 md:grid-cols-4 md:divide-x">
        {items.map((it) => (
          <div key={it.l} className="px-4 py-3 md:px-6">
            <p className="tabular text-[26px] font-semibold tracking-tight text-ink-900">{it.v}</p>
            <p className="mt-1 text-[12.5px] leading-snug text-ink-500">{it.l}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

function ProductShot() {
  return (
    <section className="bg-ink-50">
      <div className="mx-auto max-w-6xl px-5 py-16">
        <div className="mb-8 max-w-2xl">
          <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-accent-600">The product</p>
          <h2 className="mt-2 text-[26px] font-semibold tracking-tight text-ink-900">A decision cockpit, not a spreadsheet</h2>
          <p className="mt-2 text-[15px] leading-relaxed text-ink-600">Seven connected workspaces take you from data quality to forecasts, reorder decisions, budget-constrained optimization, simulation and evidence. A guided tour walks a new user through all of them in five minutes.</p>
        </div>
        <div className="overflow-hidden rounded-xl border border-ink-200 bg-white shadow-2xl shadow-ink-900/10">
          <div className="flex items-center gap-1.5 border-b border-ink-200 bg-ink-100 px-4 py-2.5">
            <span className="size-2.5 rounded-full bg-ink-300" /><span className="size-2.5 rounded-full bg-ink-300" /><span className="size-2.5 rounded-full bg-ink-300" />
            <span className="ml-3 rounded bg-white px-3 py-0.5 text-[11px] text-ink-400">optistock.ai/app</span>
          </div>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/product-dashboard.png" alt="OptiStock AI dashboard showing stock health, headline evidence and recommended orders" className="block w-full" loading="lazy" />
        </div>
      </div>
    </section>
  );
}

export default function Landing() {
  return (
    <div className="bg-white">
      <header className="sticky top-0 z-30 border-b border-white/10 bg-ink-900/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-5">
          <Logo light />
          <nav className="hidden gap-5 text-[13px] text-ink-400 md:flex" aria-label="Sections">
            <a href="#problem" className="hover:text-white">Problem</a><a href="#engine" className="hover:text-white">Method</a>
            <a href="#evidence" className="hover:text-white">Evidence</a><a href="#limits" className="hover:text-white">Limitations</a>
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <Link href="/login" className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "text-ink-300 hover:bg-white/10 hover:text-white")}>Sign in</Link>
            <Link href="/login" className={buttonVariants({ size: "sm" })}>Open the app</Link>
          </div>
        </div>
      </header>

      <section className="relative overflow-hidden bg-ink-900 text-white">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_70%_60%_at_80%_0%,rgba(76,110,245,0.22),transparent)]" />
        <div className="relative mx-auto grid max-w-6xl gap-10 px-5 py-14 lg:grid-cols-[1fr_1.05fr] lg:py-20">
          <div className="flex flex-col justify-center">
            <p className="text-[12px] font-semibold uppercase tracking-[0.12em] text-accent-400">Industrial digital artifact · CDAO 2027</p>
            <h1 className="mt-3 text-[34px] font-semibold leading-[1.1] tracking-tight sm:text-[44px]">Intelligent Inventory.<br />Mathematical Decisions.</h1>
            <p className="mt-5 max-w-xl text-[16px] leading-relaxed text-ink-300">OptiStock AI turns sales history into reorder decisions you can audit: demand forecasts evaluated on held-out data, safety stock and reorder points from first principles, constrained optimization across products, and a simulator that tests each policy against real history before you rely on it.</p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link href="/login" className={buttonVariants({ size: "lg" })}>Try the demo workspace <ArrowRight /></Link>
              <a href="#engine" className={buttonVariants({ variant: "light", size: "lg" })}>How it works</a>
            </div>
            <p className="mt-4 flex items-center gap-2 text-[12px] text-ink-400"><ShieldCheck className="size-4" aria-hidden /> No sign-up needed for the demo · isolated workspace · public data only</p>
          </div>
          <Calculator />
        </div>
      </section>

      <ResultsBand />

      <section id="problem" className="mx-auto max-w-6xl px-5 py-16">
        <div className="grid gap-10 lg:grid-cols-[1fr_1.2fr]">
          <div>
            <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-accent-600">The problem</p>
            <h2 className="mt-2 text-[26px] font-semibold tracking-tight text-ink-900">Small businesses reorder by habit, and pay for it twice</h2>
          </div>
          <div className="space-y-4 text-[15px] leading-relaxed text-ink-600">
            <p>Too much stock ties up cash and storage; too little loses sales and customers. Many small and medium retailers set reorder levels once, from intuition or a spreadsheet average, and never revisit them as demand shifts with seasons, promotions or supplier delays.</p>
            <p className="rounded-lg border-l-2 border-accent-500 bg-accent-50 px-4 py-3 text-ink-800"><b>Research question.</b> Can a forecasting-driven inventory policy reduce total inventory operating cost while maintaining a target service level, compared with traditional policies, and under which demand conditions does it fail?</p>
          </div>
        </div>
      </section>

      <section className="border-y border-ink-200 bg-ink-50">
        <div className="mx-auto max-w-6xl px-5 py-16">
          <h2 className="text-[22px] font-semibold tracking-tight text-ink-900">What the artifact does</h2>
          <div className="mt-8 grid gap-px overflow-hidden rounded-xl border border-ink-200 bg-ink-200 sm:grid-cols-2 lg:grid-cols-3">
            {CAPS.map(({ icon: Icon, title, body }) => (
              <div key={title} className="bg-white p-6">
                <Icon className="size-5 text-accent-600" aria-hidden />
                <p className="mt-3 text-[15px] font-semibold text-ink-900">{title}</p>
                <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink-600">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <ProductShot />

      <section id="engine" className="mx-auto max-w-6xl px-5 py-16">
        <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-accent-600">The mathematical engine</p>
        <h2 className="mt-2 text-[26px] font-semibold tracking-tight text-ink-900">From a sales ledger to an auditable order</h2>
        <ol className="mt-8 grid gap-3 md:grid-cols-3 lg:grid-cols-6">
          {PIPE.map(([t, d], i) => (
            <li key={t} className="relative rounded-lg border border-ink-200 bg-white p-4">
              <span className="font-mono text-[11px] text-ink-400">0{i + 1}</span>
              <p className="mt-1 text-[14px] font-semibold text-ink-900">{t}</p>
              <p className="mt-1 text-[12.5px] text-ink-500">{d}</p>
            </li>
          ))}
        </ol>
        <div className="mt-8 grid gap-6 lg:grid-cols-2">
          <div className="rounded-xl bg-ink-900 p-6 font-mono text-[13px] leading-7 text-ink-300">
            <p className="text-ink-500"># reorder decision for product i on day t</p>
            <p>IP = on_hand + on_order − backorders</p>
            <p>ROP = Σ<sub>k=1..L</sub> ŷ<sub>t+k</sub> + z<sub>α</sub> · √(L·σ<sub>e</sub>² + ȳ²·σ<sub>L</sub>²)</p>
            <p>Q* = √(2·D·S / H)</p>
            <p>if IP ≤ ROP: order n·Q*, n = ⌊(ROP − IP)/Q*⌋ + 1</p>
            <p className="text-ink-500"># then MOQ, pack size, budget and capacity</p>
          </div>
          <div className="space-y-3 text-[14px] leading-relaxed text-ink-600">
            <p><b className="text-ink-900">Why this is a mathematical artifact, not an inventory website.</b> The product is the decision model: every recommendation is computed from stated formulas, its uncertainty is estimated from out-of-sample forecast errors rather than assumed, its constraints are solved as an optimization problem, and its consequences are measured in a controlled simulation with identical demand for every policy.</p>
            <p>Cycle service level (probability of no stockout per cycle) and fill rate (share of demand served) are reported separately; they are different quantities.</p>
          </div>
        </div>
      </section>

      <section id="evidence" className="border-y border-ink-200 bg-ink-50">
        <div className="mx-auto max-w-6xl px-5 py-16"><Evidence /></div>
      </section>

      <section id="limits" className="mx-auto max-w-6xl px-5 py-16">
        <div className="grid gap-10 lg:grid-cols-[1fr_1.4fr]">
          <div>
            <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-accent-600">Limitations</p>
            <h2 className="mt-2 text-[24px] font-semibold tracking-tight text-ink-900">What this evidence does not show</h2>
          </div>
          <ul className="space-y-2.5 text-[14px] leading-relaxed text-ink-600">
            <li>• Historical sales are treated as demand; sales lost to past stockouts are invisible.</li>
            <li>• Lead times, costs and stock levels are assumptions; results are simulated, not observed savings.</li>
            <li>• About one year of data: annual seasonality cannot be learned from a single cycle.</li>
            <li>• Distribution-free safety stock raises achieved service from 76–86% to about 91%, still short of a 95% target when demand ramps up.</li>
            <li>• No policy wins everywhere: calibrated static policies are best for stable demand, adaptive ones for trends and shifts.</li>
          </ul>
        </div>
      </section>

      <section className="bg-ink-900">
        <div className="mx-auto flex max-w-6xl flex-col items-start gap-5 px-5 py-14 md:flex-row md:items-center md:justify-between">
          <div>
            <p className="text-[22px] font-semibold tracking-tight text-white">See it on real data in under five minutes.</p>
            <p className="mt-1 text-[14px] text-ink-400">Forecast, plan, optimize and simulate on the UCI sample, or upload your own sales history.</p>
          </div>
          <Link href="/login" className={buttonVariants({ size: "lg" })}><BarChart3 /> Open OptiStock AI</Link>
        </div>
      </section>
      <footer className="border-t border-white/10 bg-ink-950 py-6 text-center text-[12px] text-ink-500">OptiStock AI · prepared for the CASPAM Digital Artifact Olympiad (CDAO 2027), BZU Multan · UCI data © Chen (2015), CC BY 4.0 · <a href="/privacy" className="hover:text-ink-300 underline">Privacy</a></footer>
    </div>
  );
}
