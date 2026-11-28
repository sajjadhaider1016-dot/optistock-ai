/** Display currency = the active dataset's currency (labels only, never converted). */
let CURRENCY = "GBP";
const SYMBOL: Record<string, string> = { GBP: "£", PKR: "Rs", USD: "$", EUR: "€", INR: "₹", AED: "AED", SAR: "SAR" };
export function setCurrency(code: string | null | undefined) { if (code) CURRENCY = code; }
export function getCurrency() { return CURRENCY; }
export function currencySymbol(code: string = CURRENCY) { return SYMBOL[code] ?? code; }

export const fmt = {
  num(v: number | null | undefined, digits = 0): string {
    if (v === null || v === undefined || Number.isNaN(v)) return "–";
    return v.toLocaleString("en-GB", { maximumFractionDigits: digits, minimumFractionDigits: digits });
  },
  money(v: number | null | undefined, digits = 0, currency: string = CURRENCY): string {
    if (v === null || v === undefined || Number.isNaN(v)) return "–";
    const locale = currency === "PKR" ? "en-PK" : currency === "INR" ? "en-IN" : "en-GB";
    return v.toLocaleString(locale, { style: "currency", currency, currencyDisplay: currency === "PKR" ? "narrowSymbol" : "symbol", maximumFractionDigits: digits, minimumFractionDigits: digits });
  },
  pct(v: number | null | undefined, digits = 1): string {
    if (v === null || v === undefined || Number.isNaN(v)) return "–";
    return `${(v * 100).toFixed(digits)}%`;
  },
  signedPct(v: number | null | undefined, digits = 1): string {
    if (v === null || v === undefined || Number.isNaN(v)) return "–";
    const s = (v * 100).toFixed(digits);
    return v > 0 ? `+${s}%` : `${s}%`;
  },
  date(iso: string | null | undefined): string {
    if (!iso) return "–";
    const d = new Date(iso.length === 10 ? iso + "T00:00:00" : iso);
    return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
  },
  shortDate(iso: string): string {
    const d = new Date(iso.length === 10 ? iso + "T00:00:00" : iso);
    return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
  },
  monthTick(iso: string): string {
    const d = new Date(iso.length === 10 ? iso + "T00:00:00" : iso);
    return d.toLocaleDateString("en-GB", { month: "short", year: "2-digit" });
  },
};

export const POLICY_LABEL: Record<string, string> = {
  baseline: "Baseline (replenish sales)",
  traditional: "Traditional EOQ + ROP",
  rolling_traditional: "Ablation: re-estimated EOQ + ROP",
  forecast_driven: "Forecast-driven dynamic",
};

export const POLICY_COLOR: Record<string, string> = {
  baseline: "#94a3b8",
  traditional: "#334155",
  rolling_traditional: "#a16207",
  forecast_driven: "#3654d8",
};

export function policyColor(key: string): string {
  if (key.endsWith("|normal")) return "#cbd5e1";
  if (key.startsWith("forecast_driven[gradient")) return "#0f8a5f";
  if (key.startsWith("forecast_driven")) return POLICY_COLOR.forecast_driven;
  return POLICY_COLOR[key] ?? "#64748b";
}

export function policyLabel(key: string): string {
  if (key.endsWith("|normal")) return `${policyLabel(key.slice(0, -7))} · normal SS`;
  const m = key.match(/^forecast_driven\[(.+)\]$/);
  if (m) return `Forecast-driven (${m[1].replace("_", " ")})`;
  return POLICY_LABEL[key] ?? key;
}

export const SOURCE_LABEL: Record<string, { label: string; tone: "accent" | "warn" | "ok" }> = {
  public_uci: { label: "Public historical data", tone: "accent" },
  synthetic: { label: "Synthetic data", tone: "warn" },
  upload: { label: "Your uploaded data", tone: "ok" },
};

/** Compact policy names for chart axes. */
export function policyShort(key: string): string {
  if (key.endsWith("|normal")) return `${policyShort(key.slice(0, -7))} (normal)`;
  const m = key.match(/^forecast_driven\[(.+)\]$/);
  if (m) return `Forecast (${m[1] === "gradient_boosting" ? "GB" : m[1].toUpperCase()})`;
  return { baseline: "Baseline", traditional: "Static EOQ/ROP", rolling_traditional: "Re-estimated", forecast_driven: "Forecast-driven" }[key] ?? key;
}
