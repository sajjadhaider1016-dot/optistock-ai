"use client";

import { Copy, MessageCircle, X } from "lucide-react";
import { useState } from "react";
import { Button, Input } from "@/components/ui";
import { useAuth } from "@/hooks/useAuth";
import { fmt } from "@/lib/format";

export interface OrderLine { sku: string; description: string; qty: number; arrival?: string | null }

const MAX_LINES = 30;

/** Builds a plain-text purchase-order message (what Pakistani shops already send suppliers). */
export function buildOrderMessage(lines: OrderLine[], org: string, date = new Date()): string {
  const day = date.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
  const shown = lines.slice(0, MAX_LINES);
  const body = shown.map((l, i) => `${i + 1}. ${l.sku} – ${l.description.trim() || "item"}: ${fmt.num(l.qty)} units`).join("\n");
  const more = lines.length > MAX_LINES ? `\n…and ${lines.length - MAX_LINES} more items` : "";
  return `Purchase order – ${org}\nDate: ${day}\n\n${body}${more}\n\nTotal: ${lines.length} items, ${fmt.num(lines.reduce((s, l) => s + l.qty, 0))} units.\nPlease confirm availability and delivery date.\n\n(Prepared with OptiStock AI)`;
}

/** wa.me link: digits only; a Pakistani local number 03xx… becomes 923xx…. */
export function whatsappUrl(text: string, phone = ""): string {
  let d = phone.replace(/\D/g, "");
  if (d.startsWith("00")) d = d.slice(2);
  if (d.startsWith("0") && d.length === 11) d = "92" + d.slice(1);
  return `https://wa.me/${d}?text=${encodeURIComponent(text)}`;
}

export function WhatsAppShare({ lines, label = "Send order on WhatsApp" }: { lines: OrderLine[]; label?: string }) {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [phone, setPhone] = useState("");
  const [copied, setCopied] = useState(false);
  const usable = lines.filter((l) => l.qty > 0);
  const text = buildOrderMessage(usable, user?.organization.name ?? "My shop");
  return (
    <div className="relative">
      <Button size="sm" variant="outline" onClick={() => setOpen((o) => !o)} disabled={!usable.length} data-testid="wa-open"
        title={usable.length ? "Share these orders with a supplier" : "No orders to send"}>
        <MessageCircle className="text-[#128C7E]" /> {label}{usable.length ? ` (${usable.length})` : ""}
      </Button>
      {open && (
        <div className="absolute right-0 top-11 z-30 w-[420px] max-w-[calc(100vw-2rem)] rounded-xl border border-ink-200 bg-white p-4 shadow-2xl" role="dialog" aria-label="Send order on WhatsApp">
          <div className="mb-2 flex items-center justify-between">
            <p className="text-[13px] font-semibold text-ink-900">Purchase order message</p>
            <button onClick={() => setOpen(false)} aria-label="Close" className="text-ink-400 hover:text-ink-700"><X className="size-4" /></button>
          </div>
          <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded-md bg-ink-50 p-3 font-sans text-[12px] leading-relaxed text-ink-700" data-testid="wa-text">{text}</pre>
          <label htmlFor="wa-phone" className="mt-3 block text-[12px] font-medium text-ink-600">Supplier WhatsApp number (optional)</label>
          <Input id="wa-phone" inputMode="tel" placeholder="e.g. 0300 1234567 — leave empty to pick a contact" value={phone} onChange={(e) => setPhone(e.target.value)} className="mt-1" />
          <div className="mt-3 flex gap-2">
            <a href={whatsappUrl(text, phone)} target="_blank" rel="noopener noreferrer" className="flex-1" data-testid="wa-link">
              <Button size="sm" className="w-full bg-[#128C7E] hover:bg-[#0f7a6e]"><MessageCircle /> Open WhatsApp</Button>
            </a>
            <Button size="sm" variant="outline" onClick={async () => { await navigator.clipboard.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 1500); }}>
              <Copy /> {copied ? "Copied" : "Copy text"}
            </Button>
          </div>
          <p className="mt-2 text-[11.5px] text-ink-400">Nothing is sent automatically: WhatsApp opens with the message ready for you to review and send.</p>
        </div>
      )}
    </div>
  );
}
