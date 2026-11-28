"use client";

import { Badge, Notice, Table, Td, Th } from "@/components/ui";
import { fmt } from "@/lib/format";
import type { QualityReport } from "@/types";

const FLAG_HELP: Record<string, string> = {
  ok: "Valid sale — used for demand",
  cancellation: "Invoice starts with C — excluded from gross demand, counted separately",
  reversed_by_cancellation: "Sale exactly reversed by a later cancellation (same SKU, customer, quantity)",
  duplicate: "Exact duplicate of an earlier row",
  negative_quantity: "Negative quantity without cancellation (stock adjustment)",
  zero_quantity: "Quantity is zero",
  invalid_price: "Price ≤ 0 or missing (free items / adjustments)",
  non_product: "Service code (postage, fees, manual lines)",
  missing_sku: "No product identifier",
  missing_date: "No date",
  invalid_date: "Date could not be parsed",
  missing_quantity: "Quantity missing or non-numeric",
};

export function QualityReportView({ r }: { r: QualityReport }) {
  const flags = Object.entries(r.flag_counts).sort((a, b) => b[1] - a[1]);
  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-4">
        {[["Rows in file", fmt.num(r.rows_total)], ["Rows used", `${fmt.num(r.rows_used)} (${fmt.pct(r.rows_used / Math.max(r.rows_total, 1))})`], ["Date range", r.date_range ? `${fmt.date(r.date_range.start)} – ${fmt.date(r.date_range.end)}` : "–"], ["Products", `${fmt.num(r.products)}${r.products_imported ? ` (${r.products_imported} imported)` : ""}`]].map(([k, v]) => (
          <div key={k} className="rounded-md bg-ink-50 p-3"><p className="text-[11px] font-medium uppercase tracking-wide text-ink-500">{k}</p><p className="tabular mt-1 text-[14px] font-semibold text-ink-900">{v}</p></div>
        ))}
      </div>
      <Table>
        <thead><tr><Th>Record flag</Th><Th className="text-right">Rows</Th><Th className="text-right">Share</Th><Th>Handling</Th></tr></thead>
        <tbody>
          {flags.map(([k, v]) => (
            <tr key={k}><Td><Badge tone={k === "ok" ? "ok" : "warn"}>{k.replace(/_/g, " ")}</Badge></Td><Td className="tabular text-right">{fmt.num(v)}</Td><Td className="tabular text-right">{fmt.pct(v / r.rows_total, 2)}</Td><Td className="text-[12px] text-ink-600">{FLAG_HELP[k] ?? ""}</Td></tr>
          ))}
        </tbody>
      </Table>
      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <p className="mb-1 text-[12px] font-medium uppercase tracking-wide text-ink-500">Demand classes (ADI / CV²)</p>
          <div className="flex flex-wrap gap-1.5">{Object.entries(r.demand_classes ?? {}).map(([k, v]) => <Badge key={k} tone={k === "smooth" ? "ok" : "warn"}>{k} · {v}</Badge>)}</div>
          {r.cancelled_units > 0 && <p className="mt-3 text-[12px] text-ink-600">Cancelled units recorded separately: <b className="tabular">{fmt.num(r.cancelled_units)}</b></p>}
          {r.calendar_days_without_any_sales !== undefined && <p className="mt-1 text-[12px] text-ink-600">Calendar days with no sales for any product: <b>{r.calendar_days_without_any_sales}</b> (kept as zero-demand days)</p>}
        </div>
        <div>
          <p className="mb-1 text-[12px] font-medium uppercase tracking-wide text-ink-500">Column mapping used</p>
          <div className="flex flex-wrap gap-1.5">{Object.entries(r.column_mapping).filter(([, v]) => v).map(([k, v]) => <code key={k} className="rounded bg-ink-100 px-1.5 py-0.5 text-[11px]">{k} ← {v}</code>)}</div>
        </div>
      </div>
      {(r.warnings ?? []).map((w) => <Notice key={w} tone="warn">{w}</Notice>)}
      {r.assumptions && (
        <div>
          <p className="mb-1 text-[12px] font-medium uppercase tracking-wide text-ink-500">Operational assumptions applied (not in source data)</p>
          <ul className="grid gap-1 text-[12px] text-ink-600 md:grid-cols-2">{Object.entries(r.assumptions).map(([k, v]) => <li key={k}><span className="font-medium text-ink-800">{k.replace(/_/g, " ")}:</span> {v}</li>)}</ul>
        </div>
      )}
    </div>
  );
}

