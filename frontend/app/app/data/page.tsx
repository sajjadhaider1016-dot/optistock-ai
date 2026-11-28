"use client";

import { CheckCircle2, Database, FileUp, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { Badge, Button, Card, CardBody, CardHeader, ErrorState, Field, Input, Notice, PageHeader, Select, Skeleton, Table, Td, Th } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { useAuth } from "@/hooks/useAuth";
import { api, ApiError } from "@/lib/api";
import { fmt, SOURCE_LABEL } from "@/lib/format";
import { QualityReportView } from "@/components/QualityReport";
import type { Dataset } from "@/types";

interface Preview { filename: string; rows: number; columns: string[]; detected_mapping: Record<string, string | null>; canonical: string[]; required: string[]; preview: Record<string, string | null>[] }

export default function DataPage() {
  const list = useApi<{ items: Dataset[] }>("/datasets");
  const { user, refresh } = useAuth();
  const [currency, setCur] = useState<string>("");
  const reloadAll = () => { list.reload(); refresh(); };
  const active = list.data?.items.find((d) => d.is_active);
  const detail = useApi<Dataset>(active ? `/datasets/${active.id}` : null, [active?.id]);
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [pv, setPv] = useState<Preview | null>(null);
  const [mapping, setMapping] = useState<Record<string, string | null>>({});
  const [name, setName] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [done, setDone] = useState<Dataset | null>(null);

  const { data: caps } = useApi<{ max_upload_mb: number }>("/auth/capabilities");
  const maxMb = caps?.max_upload_mb ?? 25;

  const onPick = async (f: File | null) => {
    setFile(f); setPv(null); setErr(null); setDone(null);
    if (!f) return;
    if (f.size > maxMb * 1024 * 1024) { setErr(new ApiError(413, `File exceeds the ${maxMb} MB upload limit`)); return; }
    setBusy("preview");
    const fd = new FormData();
    fd.append("file", f);
    try {
      const p = await api<Preview>("/datasets/preview", { method: "POST", body: fd });
      setPv(p); setMapping(p.detected_mapping); setName(f.name.replace(/\.[^.]+$/, ""));
    } catch (e) { setErr(e as ApiError); } finally { setBusy(null); }
  };
  const doImport = async () => {
    if (!file) return;
    setBusy("import"); setErr(null);
    const fd = new FormData();
    fd.append("file", file); fd.append("name", name); fd.append("mapping", JSON.stringify(mapping));
    fd.append("currency", currency || user?.organization.currency || "PKR");
    try { setDone(await api<Dataset>("/datasets/upload", { method: "POST", body: fd })); setPv(null); setFile(null); reloadAll(); }
    catch (e) { setErr(e as ApiError); } finally { setBusy(null); }
  };
  const sample = async (kind: "uci" | "synthetic") => {
    setBusy(kind); setErr(null);
    try { await api("/datasets/sample", { method: "POST", json: { kind } }); reloadAll(); } catch (e) { setErr(e as ApiError); } finally { setBusy(null); }
  };
  const missingReq = pv ? pv.required.filter((r) => !mapping[r]) : [];

  return (
    <>
      <PageHeader eyebrow="Data pipeline" title="Data Management" description="Import transaction history, map columns, and inspect exactly which records were used, flagged or excluded — nothing is dropped silently." />
      {err && <div className="mb-4"><ErrorState error={err} /></div>}
      <div className="grid gap-6 xl:grid-cols-[1.2fr_1fr]">
        <Card>
          <CardHeader title="Upload sales transactions" description={`CSV or Excel (.xlsx), up to ${maxMb} MB. Needs at least product, date and quantity columns; price, invoice and customer improve cleaning. Only daily totals are stored; your file and customer IDs are discarded.`} />
          <CardBody className="space-y-4">
            <div onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); onPick(e.dataTransfer.files?.[0] ?? null); }}
              className="flex flex-col items-center justify-center rounded-md border border-dashed border-ink-300 bg-ink-50 px-6 py-8 text-center">
              <FileUp className="size-6 text-ink-400" aria-hidden />
              <p className="mt-2 text-[13px] text-ink-600">Drop a file here or</p>
              <input ref={fileRef} type="file" accept=".csv,.xlsx" className="hidden" onChange={(e) => onPick(e.target.files?.[0] ?? null)} data-testid="file-input" />
              <Button size="sm" variant="outline" className="mt-2" onClick={() => fileRef.current?.click()} loading={busy === "preview"}>Choose file</Button>
              {file && <p className="mt-2 text-[12px] text-ink-500">{file.name} · {fmt.num(file.size / 1024, 0)} KB</p>}
            </div>
            {pv && (
              <>
                <p className="text-[13px] text-ink-600"><b>{fmt.num(pv.rows)}</b> rows, {pv.columns.length} columns detected. Confirm the mapping:</p>
                <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                  {pv.canonical.map((c) => (
                    <Field key={c} label={`${c}${pv.required.includes(c) ? " *" : ""}`} htmlFor={`map-${c}`}>
                      <Select id={`map-${c}`} value={mapping[c] ?? ""} onChange={(e) => setMapping({ ...mapping, [c]: e.target.value || null })}>
                        <option value="">— none —</option>
                        {pv.columns.map((col) => <option key={col} value={col}>{col}</option>)}
                      </Select>
                    </Field>
                  ))}
                </div>
                <div className="max-h-64 overflow-auto rounded-md border border-ink-200">
                  <Table>
                    <thead><tr>{pv.columns.map((c) => <Th key={c}>{c}</Th>)}</tr></thead>
                    <tbody>{pv.preview.map((r, i) => <tr key={i}>{pv.columns.map((c) => <Td key={c} className="whitespace-nowrap text-[12px]">{r[c] ?? <span className="text-ink-300">null</span>}</Td>)}</tr>)}</tbody>
                  </Table>
                </div>
                <div className="flex flex-wrap items-end gap-3">
                  <div className="w-64"><Field label="Dataset name" htmlFor="dsname"><Input id="dsname" value={name} onChange={(e) => setName(e.target.value)} /></Field></div>
                  <div className="w-44"><Field label="Prices are in" htmlFor="dscur"><Select id="dscur" value={currency || user?.organization.currency || "PKR"} onChange={(e) => setCur(e.target.value)}>
                    {[["PKR", "Rs · Pakistani rupee"], ["GBP", "£ · British pound"], ["USD", "$ · US dollar"], ["EUR", "€ · Euro"], ["INR", "₹ · Indian rupee"], ["AED", "AED · UAE dirham"], ["SAR", "SAR · Saudi riyal"]].map(([c, l]) => <option key={c} value={c}>{l}</option>)}
                  </Select></Field></div>
                  <Button onClick={doImport} loading={busy === "import"} disabled={missingReq.length > 0} data-testid="import-button">Validate & import</Button>
                  {missingReq.length > 0 && <p className="text-[12px] text-risk-600">Map required: {missingReq.join(", ")}</p>}
                </div>
              </>
            )}
            {done && <Notice title="Import complete"><CheckCircle2 className="mr-1 inline size-4 text-ok-600" />{done.name}: {done.n_products} products, {fmt.date(done.start_date)} – {fmt.date(done.end_date)}. It is now the active dataset.</Notice>}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Sample datasets" />
          <CardBody className="space-y-3 text-[13px]">
            <div className="rounded-md border border-ink-200 p-3">
              <div className="flex items-center justify-between gap-3">
                <div><p className="font-medium text-ink-900">UCI Online Retail <Badge tone="accent">public historical</Badge></p><p className="text-[12px] text-ink-500">Real UK e-commerce transactions, Dec 2010 – Dec 2011. Top 60 products after cleaning. CC BY 4.0.</p></div>
                <Button size="sm" variant="outline" loading={busy === "uci"} onClick={() => sample("uci")}><Database /> Load</Button>
              </div>
            </div>
            <div className="rounded-md border border-ink-200 p-3">
              <div className="flex items-center justify-between gap-3">
                <div><p className="font-medium text-ink-900">Synthetic scenarios <Badge tone="warn">synthetic</Badge></p><p className="text-[12px] text-ink-500">12 generated products covering stable, seasonal, trending, intermittent, spiky and regime-shift demand (seed 7).</p></div>
                <Button size="sm" variant="outline" loading={busy === "synthetic"} onClick={() => sample("synthetic")}><Database /> Load</Button>
              </div>
            </div>
          </CardBody>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader title="Import history & dataset selection" />
        {list.loading && !list.data ? <CardBody><Skeleton className="h-24" /></CardBody> : (
          <Table>
            <thead><tr><Th>Name</Th><Th>Source</Th><Th className="text-right">Products</Th><Th>Period</Th><Th>Version</Th><Th>Imported</Th><Th /></tr></thead>
            <tbody>
              {(list.data?.items ?? []).length === 0 && <tr><Td colSpan={7} className="text-ink-500">No datasets yet.</Td></tr>}
              {(list.data?.items ?? []).map((d) => (
                <tr key={d.id} className={d.is_active ? "bg-accent-50/50" : ""}>
                  <Td className="font-medium">{d.name} {d.is_active && <Badge tone="accent">active</Badge>}</Td>
                  <Td><Badge tone={SOURCE_LABEL[d.source]?.tone ?? "neutral"}>{SOURCE_LABEL[d.source]?.label ?? d.source}</Badge></Td>
                  <Td className="tabular text-right">{d.n_products} <span className="text-[11px] text-ink-400">{d.currency}</span></Td>
                  <Td className="whitespace-nowrap">{fmt.date(d.start_date)} – {fmt.date(d.end_date)}</Td>
                  <Td className="font-mono text-[11px] text-ink-500">{d.version}</Td>
                  <Td className="whitespace-nowrap text-ink-500">{new Date(d.created_at).toLocaleString("en-GB")}</Td>
                  <Td className="whitespace-nowrap text-right">
                    {!d.is_active && <Button size="sm" variant="ghost" onClick={async () => { await api(`/datasets/${d.id}/activate`, { method: "POST" }); reloadAll(); }}>Activate</Button>}
                    <Button size="sm" variant="ghost" aria-label={`Delete ${d.name}`} onClick={async () => { if (confirm(`Delete dataset "${d.name}" and all its products, forecasts and runs? This cannot be undone.`)) { await api(`/datasets/${d.id}`, { method: "DELETE" }); list.reload(); } }}><Trash2 /></Button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>

      {detail.data?.quality_report && (
        <Card className="mt-6">
          <CardHeader title={`Data quality report · ${detail.data.name}`} description={detail.data.source_detail} />
          <CardBody><QualityReportView r={detail.data.quality_report} /></CardBody>
        </Card>
      )}
    </>
  );
}
