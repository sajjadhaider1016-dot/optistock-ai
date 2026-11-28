import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Button, Notice, Slider, Tabs } from "@/components/ui";
import { loginSchema, registerSchema } from "@/features/auth/AuthForm";
import { api, ApiError, downloadCsv } from "@/lib/api";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }), useSearchParams: () => new URLSearchParams(), usePathname: () => "/app" }));

afterEach(() => vi.restoreAllMocks());

describe("auth validation schemas", () => {
  it("rejects weak passwords and bad emails", () => {
    expect(registerSchema.safeParse({ organization: "Acme", email: "a@b.co", password: "short" }).success).toBe(false);
    expect(registerSchema.safeParse({ organization: "Acme", email: "a@b.co", password: "alllowercase1" }).success).toBe(false);
    expect(registerSchema.safeParse({ organization: "Acme", email: "nope", password: "GoodPassw0rd" }).success).toBe(false);
    expect(registerSchema.safeParse({ organization: "Acme", email: "a@b.co", password: "GoodPassw0rd" }).success).toBe(true);
    expect(loginSchema.safeParse({ email: "a@b.co", password: "" }).success).toBe(false);
  });
});

describe("UI primitives", () => {
  it("Button shows loading state and is disabled", () => {
    render(<Button loading>Run</Button>);
    expect(screen.getByRole("button", { name: /run/i })).toBeDisabled();
  });
  it("Tabs switch value", () => {
    const onChange = vi.fn();
    render(<Tabs value="a" onChange={onChange} items={[{ value: "a", label: "A" }, { value: "b", label: "B" }]} />);
    fireEvent.click(screen.getByRole("tab", { name: "B" }));
    expect(onChange).toHaveBeenCalledWith("b");
    expect(screen.getByRole("tab", { name: "A" })).toHaveAttribute("aria-selected", "true");
  });
  it("Slider reports numeric value", () => {
    const onChange = vi.fn();
    render(<Slider id="s" label="Lead time" value={7} min={1} max={30} step={1} onChange={onChange} />);
    fireEvent.change(screen.getByLabelText("Lead time"), { target: { value: "12" } });
    expect(onChange).toHaveBeenCalledWith(12);
  });
  it("risk Notice is announced as alert", () => {
    render(<Notice tone="risk">Boom</Notice>);
    expect(screen.getByRole("alert")).toHaveTextContent("Boom");
  });
});

describe("api client", () => {
  it("parses structured errors", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ error: { code: 422, message: "Validation failed" } }), { status: 422 }));
    await expect(api("/x", { method: "POST", json: {} })).rejects.toMatchObject({ status: 422, message: "Validation failed" });
  });
  it("retries GET once on 503 then succeeds", async () => {
    const f = vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response("", { status: 503 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    await expect(api("/health")).resolves.toEqual({ ok: true });
    expect(f).toHaveBeenCalledTimes(2);
  });
  it("network failure becomes ApiError(0)", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("fail"));
    const p = api("/x", { method: "POST" });
    await expect(p).rejects.toBeInstanceOf(ApiError);
  });
  it("CSV export neutralises formula injection", async () => {
    const created: Blob[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(URL, "createObjectURL").mockImplementation((b) => { created.push(b as Blob); return "blob:x"; });
    downloadCsv([{ a: "=cmd()", b: "x,y" }], "t.csv");
    await waitFor(() => expect(created.length).toBe(1));
    const text = await new Promise<string>((res) => { const fr = new FileReader(); fr.onload = () => res(String(fr.result)); fr.readAsText(created[0]); });
    expect(text).toContain("'=cmd()");
    expect(text).toContain('"x,y"');
  });
});
