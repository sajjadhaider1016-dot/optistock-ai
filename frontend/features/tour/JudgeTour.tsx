"use client";

import { Check, ChevronRight, Compass, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";

export const TOUR_STEPS = [
  { href: "/app", title: "The problem in numbers", say: "60 real products, KPIs computed live. Stock & costs start as labelled assumptions." },
  { href: "/app/data", title: "Transparent data", say: "541,909 real transactions; every excluded row is counted by reason, nothing dropped silently." },
  { href: "/app/forecasting", title: "Honest forecasting", say: "Run a forecast: held-out backtests against naive baselines, calibrated intervals." },
  { href: "/app/inventory", title: "The mathematical decision", say: "Toggle Empirical vs Normal safety stock; open a row for the full derivation; upload your own stock." },
  { href: "/app/optimization", title: "Optimization Lab", say: "Drag any slider: the model re-solves live. Multi-product plan splits a budget with a MILP." },
  { href: "/app/simulation", title: "Proof by simulation", say: "Same demand, same lead times, four policies: see stockouts and costs day by day." },
  { href: "/app/research", title: "Measured value", say: "Textbook formula: 76% service. Ours: 90.5% at 21% lower cost (p = 0.008). Download the PDF." },
] as const;

const KEY = "optistock-tour-v1";

function load(): { visited: string[]; open: boolean; dismissed: boolean } {
  if (typeof window === "undefined") return { visited: [], open: false, dismissed: false };
  try {
    return { visited: [], open: false, dismissed: false, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
  } catch {
    return { visited: [], open: false, dismissed: false };
  }
}

/** Floating 5-minute demo guide. Progress is tracked by the pages actually visited. */
export function JudgeTour() {
  const path = usePathname();
  const [state, setState] = useState<{ visited: string[]; open: boolean; dismissed: boolean } | null>(null);

  useEffect(() => setState(load()), []);
  useEffect(() => {
    if (!state) return;
    const step = TOUR_STEPS.find((s) => s.href === path);
    if (step && !state.visited.includes(step.href)) {
      const next = { ...state, visited: [...state.visited, step.href] };
      setState(next);
      localStorage.setItem(KEY, JSON.stringify(next));
    }
  }, [path, state]);

  if (!state) return null;
  const save = (n: typeof state) => { setState(n); localStorage.setItem(KEY, JSON.stringify(n)); };
  const done = state.visited.length;
  const nextStep = TOUR_STEPS.find((s) => !state.visited.includes(s.href));
  const current = TOUR_STEPS.findIndex((s) => s.href === path);

  if (!state.open) {
    return (
      <button onClick={() => save({ ...state, open: true })} data-testid="tour-open"
        className="fixed bottom-5 right-5 z-40 flex items-center gap-2 rounded-full bg-ink-900 py-2.5 pl-3.5 pr-4 text-[13px] font-medium text-white shadow-lg shadow-ink-900/20 ring-1 ring-white/10 hover:bg-ink-800">
        <Compass className="size-4 text-accent-400" aria-hidden /> Guided tour
        <span className="tabular rounded-full bg-white/10 px-1.5 text-[11px]">{done}/{TOUR_STEPS.length}</span>
      </button>
    );
  }
  return (
    <aside aria-label="Guided tour" data-testid="tour-panel"
      className="fixed bottom-5 right-5 z-40 w-[340px] max-w-[calc(100vw-2.5rem)] overflow-hidden rounded-xl bg-white shadow-2xl shadow-ink-900/20 ring-1 ring-ink-200">
      <div className="flex items-center justify-between bg-ink-900 px-4 py-3 text-white">
        <div>
          <p className="flex items-center gap-2 text-[13px] font-semibold"><Compass className="size-4 text-accent-400" aria-hidden /> 5-minute guided tour</p>
          <p className="text-[11.5px] text-ink-400">{done} of {TOUR_STEPS.length} steps visited</p>
        </div>
        <button onClick={() => save({ ...state, open: false })} aria-label="Minimise tour" className="rounded p-1 text-ink-400 hover:bg-white/10 hover:text-white"><X className="size-4" /></button>
      </div>
      <div className="h-1 bg-ink-100"><div className="h-full bg-accent-500 transition-all" style={{ width: `${(done / TOUR_STEPS.length) * 100}%` }} /></div>
      <ol className="max-h-[52vh] overflow-y-auto p-2">
        {TOUR_STEPS.map((s, i) => {
          const visited = state.visited.includes(s.href);
          const here = i === current;
          return (
            <li key={s.href}>
              <Link href={s.href} className={cn("flex gap-3 rounded-lg px-2.5 py-2 transition-colors", here ? "bg-accent-50" : "hover:bg-ink-50")}>
                <span className={cn("mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold",
                  visited ? "bg-ok-600 text-white" : here ? "bg-accent-600 text-white" : "bg-ink-100 text-ink-500")}>
                  {visited ? <Check className="size-3" aria-hidden /> : i + 1}
                </span>
                <span className="min-w-0">
                  <span className={cn("block text-[13px] font-medium", here ? "text-accent-600" : "text-ink-800")}>{s.title}</span>
                  {here && <span className="mt-0.5 block text-[12px] leading-snug text-ink-600">{s.say}</span>}
                </span>
              </Link>
            </li>
          );
        })}
      </ol>
      <div className="flex items-center justify-between border-t border-ink-100 px-4 py-2.5">
        <button onClick={() => save({ visited: [], open: true, dismissed: false })} className="text-[12px] text-ink-400 hover:text-ink-700">Reset</button>
        {nextStep ? (
          <Link href={nextStep.href} className="flex items-center gap-1 text-[13px] font-medium text-accent-600 hover:underline" data-testid="tour-next">
            Next: {nextStep.title} <ChevronRight className="size-4" aria-hidden />
          </Link>
        ) : <span className="text-[12.5px] font-medium text-ok-600">Tour complete</span>}
      </div>
    </aside>
  );
}
