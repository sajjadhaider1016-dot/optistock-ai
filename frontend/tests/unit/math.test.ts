import { describe, expect, it } from "vitest";
import { eoq, loss, normCdf, normInv, policy, safetyStock } from "@/lib/inventoryMath";
import { fmt, policyLabel } from "@/lib/format";

describe("inventory math (mirrors backend known-answer tests)", () => {
  it("EOQ textbook example", () => {
    expect(eoq(1000, 10, 0.5)).toBeCloseTo(200, 6);
    expect(() => eoq(100, 10, 0)).toThrow();
  });
  it("z-values", () => {
    expect(normInv(0.95)).toBeCloseTo(1.6449, 4);
    expect(normInv(0.99)).toBeCloseTo(2.3263, 4);
    expect(normInv(0.5)).toBeCloseTo(0, 8);
    expect(() => normInv(1)).toThrow();
  });
  it("normal CDF and loss function", () => {
    expect(normCdf(0)).toBeCloseTo(0.5, 6);
    expect(normCdf(1.96)).toBeCloseTo(0.975, 4);
    expect(loss(0)).toBeCloseTo(0.398942, 5);
  });
  it("safety stock constant and variable lead time", () => {
    expect(safetyStock(normInv(0.95), 10, 9)).toBeCloseTo(49.346, 2);
    expect(safetyStock(2, 5, 4, 1, 20)).toBeCloseTo(2 * Math.sqrt(500), 6);
  });
  it("policy: ROP = μL + SS and fill rate differs from CSL", () => {
    const r = policy({ mu: 20, sigma: 6, L: 7, sigmaL: 0, sl: 0.95, S: 50, H: 2, p: 4 });
    expect(r.rop).toBeCloseTo(140 + r.ss, 8);
    expect(r.fill).toBeGreaterThan(0.95);
    expect(r.fill).toBeLessThan(1);
    expect(r.total).toBeCloseTo(r.ordering + r.holding + r.shortage, 8);
  });
});

describe("formatting", () => {
  it("handles nulls and percentages", () => {
    expect(fmt.num(null)).toBe("–");
    expect(fmt.pct(0.1234)).toBe("12.3%");
    expect(fmt.signedPct(0.05)).toBe("+5.0%");
    expect(fmt.signedPct(-0.05)).toBe("-5.0%");
  });
  it("labels policies including forecaster variants", () => {
    expect(policyLabel("forecast_driven[ses]")).toBe("Forecast-driven (ses)");
    expect(policyLabel("traditional")).toBe("Traditional EOQ + ROP");
  });
});

describe("policy labels for safety-stock variants", () => {
  it("marks normal-formula variants", () => {
    expect(policyLabel("traditional|normal")).toBe("Traditional EOQ + ROP · normal SS");
    expect(policyLabel("forecast_driven[ses]|normal")).toBe("Forecast-driven (ses) · normal SS");
  });
});

import { buildOrderMessage, whatsappUrl } from "@/features/inventory/WhatsAppShare";
describe("WhatsApp purchase order", () => {
  it("formats lines and totals", () => {
    const t = buildOrderMessage([{ sku: "A1", description: "Tea 500g", qty: 1200 }, { sku: "B2", description: "Sugar", qty: 40 }], "Multan Traders", new Date("2026-12-01"));
    expect(t).toContain("Purchase order – Multan Traders");
    expect(t).toContain("1. A1 – Tea 500g: 1,200 units");
    expect(t).toContain("Total: 2 items, 1,240 units.");
  });
  it("normalises Pakistani numbers and encodes text", () => {
    expect(whatsappUrl("hi there", "0300 1234567")).toBe("https://wa.me/923001234567?text=hi%20there");
    expect(whatsappUrl("x", "+92 300 1234567")).toBe("https://wa.me/923001234567?text=x");
    expect(whatsappUrl("x")).toBe("https://wa.me/?text=x");
  });
});
