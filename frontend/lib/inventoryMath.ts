/** Client-side mirror of backend/app/inventory/formulas.py, used only for the
 * landing-page demonstration. Tested against the same textbook values. */

/** Inverse standard normal CDF (Acklam, rel. error < 1.15e-9). */
export function normInv(p: number): number {
  if (!(p > 0 && p < 1)) throw new Error("p must be in (0, 1)");
  const a = [-3.969683028665376e1, 2.209460984245205e2, -2.759285104469687e2, 1.38357751867269e2, -3.066479806614716e1, 2.506628277459239];
  const b = [-5.447609879822406e1, 1.615858368580409e2, -1.556989798598866e2, 6.680131188771972e1, -1.328068155288572e1];
  const c = [-7.784894002430293e-3, -3.223964580411365e-1, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783];
  const d = [7.784695709041462e-3, 3.224671290700398e-1, 2.445134137142996, 3.754408661907416];
  const lo = 0.02425, hi = 1 - lo;
  let q: number, r: number;
  if (p < lo) { q = Math.sqrt(-2 * Math.log(p)); return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1); }
  if (p > hi) { q = Math.sqrt(-2 * Math.log(1 - p)); return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1); }
  q = p - 0.5; r = q * q;
  return ((((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q) / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
}

export function normPdf(z: number) { return Math.exp(-0.5 * z * z) / Math.sqrt(2 * Math.PI); }

/** Standard normal CDF via erf approximation (Abramowitz–Stegun 7.1.26, |ε| < 1.5e-7). */
export function normCdf(z: number) {
  const t = 1 / (1 + 0.3275911 * Math.abs(z) / Math.SQRT2);
  const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-(z * z) / 2);
  return z >= 0 ? 0.5 * (1 + y) : 0.5 * (1 - y);
}

export const loss = (z: number) => normPdf(z) - z * (1 - normCdf(z));

export function eoq(D: number, S: number, H: number) {
  if (D < 0 || S < 0 || H <= 0) throw new Error("invalid EOQ inputs");
  return Math.sqrt((2 * D * S) / H);
}

export function safetyStock(z: number, sigmaD: number, L: number, sigmaL = 0, mu = 0) {
  return z * Math.sqrt(L * sigmaD * sigmaD + mu * mu * sigmaL * sigmaL);
}

export function policy(input: { mu: number; sigma: number; L: number; sigmaL: number; sl: number; S: number; H: number; p: number }) {
  const z = normInv(input.sl);
  const ss = safetyStock(z, input.sigma, input.L, input.sigmaL, input.mu);
  const rop = input.mu * input.L + ss;
  const D = input.mu * 365;
  const Q = eoq(D, input.S, input.H);
  const sigmaLTD = Math.sqrt(input.L * input.sigma ** 2 + input.mu ** 2 * input.sigmaL ** 2);
  const fill = Q > 0 ? Math.max(0, 1 - (sigmaLTD * loss(z)) / Q) : 0;
  const ordering = Q > 0 ? (D / Q) * input.S : 0;
  const holding = input.H * (Q / 2 + ss);
  const shortage = Q > 0 ? input.p * (D / Q) * sigmaLTD * loss(z) : 0;
  return { z, ss, rop, Q, fill, ordering, holding, shortage, total: ordering + holding + shortage };
}
