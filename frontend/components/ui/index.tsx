/* Design-system primitives, written in the shadcn/ui pattern (source-owned
 * components built on Tailwind + class-variance-authority). */
"use client";

import { cva, type VariantProps } from "class-variance-authority";
import { AlertTriangle, Info, Loader2 } from "lucide-react";
import * as React from "react";
import { cn } from "@/lib/utils";

export const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-medium transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "bg-accent-600 text-white hover:bg-accent-500 shadow-sm",
        dark: "bg-ink-900 text-white hover:bg-ink-700",
        outline: "border border-ink-200 bg-white text-ink-800 hover:bg-ink-50",
        ghost: "text-ink-600 hover:bg-ink-100 hover:text-ink-900",
        link: "text-accent-600 underline-offset-4 hover:underline px-0",
        light: "bg-white/10 text-white hover:bg-white/20 border border-white/15",
      },
      size: { sm: "h-8 px-3 text-[13px]", md: "h-9 px-4", lg: "h-11 px-6 text-[15px]", icon: "h-8 w-8" },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  loading?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, loading, children, disabled, ...props }, ref) => (
    <button ref={ref} className={cn(buttonVariants({ variant, size }), className)} disabled={disabled || loading} {...props}>
      {loading && <Loader2 className="animate-spin" aria-hidden />}
      {children}
    </button>
  ),
);
Button.displayName = "Button";

export function Card({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-[10px] border border-ink-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]", className)} {...p} />;
}

export function CardHeader({ title, description, action, className }: { title: React.ReactNode; description?: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-x-4 gap-y-2 border-b border-ink-100 px-5 py-4 md:flex-nowrap", className)}>
      <div className="min-w-0 flex-1">
        <h3 className="text-[15px] font-semibold tracking-tight text-ink-900">{title}</h3>
        {description && <p className="mt-0.5 text-[13px] leading-relaxed text-ink-500">{description}</p>}
      </div>
      {action && <div className="flex shrink-0 items-center gap-2">{action}</div>}
    </div>
  );
}

export function CardBody({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5", className)} {...p} />;
}

const badgeVariants = cva("inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium uppercase tracking-wide", {
  variants: {
    tone: {
      neutral: "bg-ink-100 text-ink-600",
      accent: "bg-accent-100 text-accent-600",
      ok: "bg-ok-50 text-ok-600",
      warn: "bg-warn-50 text-warn-600",
      risk: "bg-risk-50 text-risk-600",
      dark: "bg-ink-800 text-ink-200",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export function Badge({ tone, className, ...p }: React.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...p} />;
}

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(({ className, ...p }, ref) => (
  <input
    ref={ref}
    className={cn("h-9 w-full rounded-md border border-ink-200 bg-white px-3 text-sm text-ink-900 placeholder:text-ink-400 focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-100 disabled:bg-ink-50", className)}
    {...p}
  />
));
Input.displayName = "Input";

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(({ className, children, ...p }, ref) => (
  <select
    ref={ref}
    className={cn("h-9 w-full rounded-md border border-ink-200 bg-white px-2.5 text-sm text-ink-900 focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-100", className)}
    {...p}
  >
    {children}
  </select>
));
Select.displayName = "Select";

export function Label({ className, ...p }: React.LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={cn("mb-1.5 block text-[12px] font-medium text-ink-600", className)} {...p} />;
}

export function Field({ label, hint, children, htmlFor }: { label: string; hint?: string; children: React.ReactNode; htmlFor?: string }) {
  return (
    <div>
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
      {hint && <p className="mt-1 text-[11px] text-ink-400">{hint}</p>}
    </div>
  );
}

export function Slider({ label, value, min, max, step, onChange, format, id }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void; format?: (v: number) => string; id: string }) {
  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between">
        <label htmlFor={id} className="text-[12px] font-medium text-ink-600">{label}</label>
        <span className="tabular text-[13px] font-semibold text-ink-900">{format ? format(value) : value}</span>
      </div>
      <input id={id} type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full" />
    </div>
  );
}

export function Stat({ label, value, sub, tone, icon }: { label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: "ok" | "warn" | "risk" | "accent"; icon?: React.ReactNode }) {
  const toneCls = { ok: "text-ok-600", warn: "text-warn-600", risk: "text-risk-600", accent: "text-accent-600" }[tone ?? "accent"];
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between">
        <p className="text-[12px] font-medium uppercase tracking-wide text-ink-500">{label}</p>
        {icon && <span className={cn("[&_svg]:size-4", toneCls)}>{icon}</span>}
      </div>
      <p className="tabular mt-2 text-[26px] font-semibold leading-none tracking-tight text-ink-900">{value}</p>
      {sub && <p className="mt-2 text-[12px] leading-snug text-ink-500">{sub}</p>}
    </Card>
  );
}

export function Notice({ tone = "info", title, children, className }: { tone?: "info" | "warn" | "risk"; title?: string; children: React.ReactNode; className?: string }) {
  const cls = { info: "border-accent-100 bg-accent-50 text-ink-700", warn: "border-warn-600/20 bg-warn-50 text-ink-700", risk: "border-risk-600/20 bg-risk-50 text-ink-700" }[tone];
  const Icon = tone === "info" ? Info : AlertTriangle;
  const ic = { info: "text-accent-600", warn: "text-warn-600", risk: "text-risk-600" }[tone];
  return (
    <div role={tone === "risk" ? "alert" : "note"} className={cn("flex gap-2.5 rounded-md border px-3.5 py-2.5 text-[13px] leading-relaxed", cls, className)}>
      <Icon className={cn("mt-0.5 size-4 shrink-0", ic)} aria-hidden />
      <div>
        {title && <p className="font-semibold text-ink-900">{title}</p>}
        {children}
      </div>
    </div>
  );
}

export function Tabs<T extends string>({ value, onChange, items, className }: { value: T; onChange: (v: T) => void; items: { value: T; label: string }[]; className?: string }) {
  return (
    <div role="tablist" className={cn("inline-flex rounded-md border border-ink-200 bg-ink-50 p-0.5", className)}>
      {items.map((it) => (
        <button
          key={it.value}
          role="tab"
          aria-selected={value === it.value}
          onClick={() => onChange(it.value)}
          className={cn("rounded px-3 py-1.5 text-[13px] font-medium transition-colors", value === it.value ? "bg-white text-ink-900 shadow-sm" : "text-ink-500 hover:text-ink-800")}
        >
          {it.label}
        </button>
      ))}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded bg-ink-100", className)} />;
}

export function Empty({ title, children, action }: { title: string; children?: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-[10px] border border-dashed border-ink-300 bg-white px-6 py-14 text-center">
      <p className="text-[15px] font-semibold text-ink-800">{title}</p>
      {children && <div className="mt-1 max-w-md text-[13px] text-ink-500">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Table({ className, ...p }: React.TableHTMLAttributes<HTMLTableElement>) {
  return (
    <div className="overflow-x-auto">
      <table className={cn("w-full border-collapse text-[13px]", className)} {...p} />
    </div>
  );
}
export function Th({ className, ...p }: React.ThHTMLAttributes<HTMLTableCellElement>) {
  return <th className={cn("whitespace-nowrap border-b border-ink-200 bg-ink-50 px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-ink-500", className)} {...p} />;
}
export function Td({ className, ...p }: React.TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn("border-b border-ink-100 px-3 py-2 align-top text-ink-800", className)} {...p} />;
}

export function ErrorState({ error, onRetry }: { error: { message: string; status?: number }; onRetry?: () => void }) {
  return (
    <Notice tone="risk" title={error.status ? `Error ${error.status}` : "Error"}>
      <span>{error.message}</span>
      {onRetry && (
        <button onClick={onRetry} className="ml-2 font-medium text-accent-600 underline-offset-2 hover:underline">
          Retry
        </button>
      )}
    </Notice>
  );
}

export function PageHeader({ title, description, actions, eyebrow }: { title: string; description?: React.ReactNode; actions?: React.ReactNode; eyebrow?: string }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <p className="mb-1 text-[12px] font-semibold uppercase tracking-[0.08em] text-accent-600">{eyebrow}</p>}
        <h1 className="text-[22px] font-semibold tracking-tight text-ink-900 sm:text-[24px]">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-[14px] leading-relaxed text-ink-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
