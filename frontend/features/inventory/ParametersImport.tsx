"use client";

import { CheckCircle2, FileDown, FileUp, X } from "lucide-react";
import { useRef, useState } from "react";
import { Button, Card, CardBody, CardHeader, ErrorState, Notice, Table, Td, Th } from "@/components/ui";
import { api, ApiError, downloadUrl } from "@/lib/api";

interface ImportResult {
  applied: boolean; dry_run: boolean; valid_rows?: number; updated?: number; error_count: number;
  errors: { row: number; sku: string; field: string; message: string }[]; unknown_skus: string[]; unknown_count: number;
}

/** Bulk replace assumed stock & cost parameters with the business's own numbers. */
export function ParametersImport({ onApplied }: { onApplied: () => void }) {
  const ref = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [check, setCheck] = useState<ImportResult | null>(null);
  const [done, setDone] = useState<ImportResult | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  const send = async (f: File, dry: boolean) => {
    const fd = new FormData();
    fd.append("file", f);
    fd.append("dry_run", String(dry));
    return api<ImportResult>("/products/parameters/import", { method: "POST", body: fd });
  };
  const pick = async (f: File | null) => {
    setCheck(null); setDone(null); setErr(null); setFile(f);
    if (!f) return;
    setBusy(true);
    try { setCheck(await send(f, true)); } catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  };
  const apply = async () => {
    if (!file) return;
    setBusy(true);
    try { const r = await send(file, false); setDone(r); setCheck(null); onApplied(); }
    catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  };
  const reset = () => { setFile(null); setCheck(null); setDone(null); setErr(null); if (ref.current) ref.current.value = ""; };

  return (
    <Card className="mb-5">
      <CardHeader title="Your stock levels & supplier terms"
        description="Replace the assumed values with your own: download the template (pre-filled with current values), edit on-hand stock, costs, lead times, MOQ and pack sizes in Excel, then upload. Rows are validated before anything changes."
        action={<>
          <a href={downloadUrl("/products/parameters/template.csv")}><Button variant="outline" size="sm"><FileDown /> Template CSV</Button></a>
          <input ref={ref} type="file" accept=".csv,.xlsx" className="hidden" onChange={(e) => pick(e.target.files?.[0] ?? null)} data-testid="params-file" />
          <Button size="sm" onClick={() => ref.current?.click()} loading={busy && !check}><FileUp /> Upload</Button>
        </>} />
      {(check || done || err) && (
        <CardBody className="space-y-3">
          {err && <ErrorState error={err} />}
          {done && (
            <Notice title="Parameters updated">
              <CheckCircle2 className="mr-1 inline size-4 text-ok-600" />{done.updated} products updated; recommendations recalculated.
              {done.unknown_count > 0 && ` ${done.unknown_count} SKUs in the file are not in the active dataset and were ignored.`}
            </Notice>
          )}
          {check && (
            <>
              {check.error_count === 0 ? (
                <Notice title={`Validation passed: ${check.valid_rows} products ready to update`}>
                  {check.unknown_count > 0 && `${check.unknown_count} unknown SKUs will be ignored (${check.unknown_skus.slice(0, 5).join(", ")}${check.unknown_count > 5 ? "…" : ""}). `}
                  Nothing has changed yet.
                </Notice>
              ) : (
                <Notice tone="risk" title={`${check.error_count} problems found — nothing was changed`}>Fix the rows below and upload again.</Notice>
              )}
              {check.errors.length > 0 && (
                <div className="max-h-56 overflow-auto rounded-md border border-ink-200">
                  <Table>
                    <thead><tr><Th>Row</Th><Th>SKU</Th><Th>Column</Th><Th>Problem</Th></tr></thead>
                    <tbody>{check.errors.map((e, i) => <tr key={i}><Td className="tabular">{e.row}</Td><Td className="font-mono text-[12px]">{e.sku}</Td><Td>{e.field}</Td><Td className="text-risk-600">{e.message}</Td></tr>)}</tbody>
                  </Table>
                </div>
              )}
              <div className="flex gap-2">
                {check.error_count === 0 && (check.valid_rows ?? 0) > 0 && <Button size="sm" onClick={apply} loading={busy} data-testid="params-apply">Apply {check.valid_rows} updates</Button>}
                <Button size="sm" variant="ghost" onClick={reset}><X /> Cancel</Button>
              </div>
            </>
          )}
        </CardBody>
      )}
    </Card>
  );
}
