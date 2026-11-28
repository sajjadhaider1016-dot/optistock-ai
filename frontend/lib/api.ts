/** Thin fetch wrapper. All requests are same-origin (/api/v1 is proxied by
 * Next.js to FastAPI) and carry the httpOnly session cookie. */

export class ApiError extends Error {
  status: number;
  details?: unknown;
  constructor(status: number, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

const BASE = "/api/v1";

async function parse(res: Response) {
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!res.ok) {
    const err = (body as { error?: { message?: string; details?: unknown } } | null)?.error;
    const msg = typeof err?.message === "string" ? err.message : `Request failed (${res.status})`;
    throw new ApiError(res.status, msg, err?.details);
  }
  return body;
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}, retries = 1): Promise<T> {
  const { json, headers, ...rest } = init;
  const opts: RequestInit = {
    credentials: "include",
    ...rest,
    headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  };
  try {
    const res = await fetch(BASE + path, opts);
    // retry once on transient gateway errors for idempotent requests
    if ([502, 503, 504].includes(res.status) && retries > 0 && (!opts.method || opts.method === "GET")) {
      await new Promise((r) => setTimeout(r, 800));
      return api<T>(path, init, retries - 1);
    }
    return (await parse(res)) as T;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (retries > 0 && (!opts.method || opts.method === "GET")) {
      await new Promise((r) => setTimeout(r, 800));
      return api<T>(path, init, retries - 1);
    }
    throw new ApiError(0, "Cannot reach the OptiStock API. Is the backend running?");
  }
}

export function downloadUrl(path: string) {
  return BASE + path;
}

export function downloadJson(data: unknown, filename: string) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  triggerDownload(blob, filename);
}

export function downloadCsv(rows: Record<string, unknown>[], filename: string) {
  if (!rows.length) return;
  const cols = Object.keys(rows[0]);
  const esc = (v: unknown) => {
    const s = v === null || v === undefined ? "" : String(v);
    const safe = /^[=+\-@]/.test(s) ? "'" + s : s;
    return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
  };
  const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n");
  triggerDownload(new Blob([csv], { type: "text/csv" }), filename);
}

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
