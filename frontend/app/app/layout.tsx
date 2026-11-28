"use client";

import { Boxes, ChevronDown, Database, FlaskConical, LayoutDashboard, LineChart, LogOut, Menu, Settings, Sigma, Workflow, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Logo } from "@/components/Logo";
import { Badge, Skeleton } from "@/components/ui";
import { JudgeTour } from "@/features/tour/JudgeTour";
import { useApi } from "@/hooks/useApi";
import { AuthProvider, useAuth } from "@/hooks/useAuth";
import { SOURCE_LABEL } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Dataset } from "@/types";

const SECTIONS = [
  { label: "Overview", items: [{ href: "/app", label: "Dashboard", icon: LayoutDashboard }] },
  {
    label: "Decide",
    items: [
      { href: "/app/forecasting", label: "Demand Forecasting", icon: LineChart },
      { href: "/app/inventory", label: "Inventory Planning", icon: Boxes },
      { href: "/app/optimization", label: "Optimization Lab", icon: Sigma },
    ],
  },
  {
    label: "Validate",
    items: [
      { href: "/app/simulation", label: "Policy Simulator", icon: Workflow },
      { href: "/app/research", label: "Research & Evidence", icon: FlaskConical },
    ],
  },
  { label: "Data", items: [{ href: "/app/data", label: "Data Management", icon: Database }, { href: "/app/settings", label: "Settings & Privacy", icon: Settings }] },
];
const ALL = SECTIONS.flatMap((s) => s.items);

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("") || "U";
}

function AccountMenu() {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  if (!user) return null;
  const name = user.full_name || user.organization.name;
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} className="flex items-center gap-2 rounded-md py-1 pl-1 pr-2 hover:bg-ink-100" aria-haspopup="menu" aria-expanded={open}>
        <span className="flex size-7 items-center justify-center rounded-full bg-ink-900 text-[11px] font-semibold text-white">{initials(name)}</span>
        <span className="hidden max-w-[160px] truncate text-[13px] font-medium text-ink-700 md:inline">{user.organization.name}</span>
        <ChevronDown className="size-3.5 text-ink-400" aria-hidden />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-10 z-50 w-64 overflow-hidden rounded-lg border border-ink-200 bg-white shadow-xl">
          <div className="border-b border-ink-100 px-4 py-3">
            <p className="truncate text-[13px] font-semibold text-ink-900">{user.organization.name}</p>
            <p className="truncate text-[12px] text-ink-500">{user.role === "demo" ? "Private demo workspace · expires in 24 h" : user.email}</p>
            <Badge tone={user.role === "demo" ? "warn" : "accent"} className="mt-2">{user.role}</Badge>
          </div>
          <button role="menuitem" onClick={async () => { await logout(); router.replace("/"); }} className="flex w-full items-center gap-2 px-4 py-2.5 text-[13px] text-ink-700 hover:bg-ink-50">
            <LogOut className="size-4" aria-hidden /> Sign out
          </button>
        </div>
      )}
    </div>
  );
}

function DatasetChip() {
  const { data } = useApi<{ items: Dataset[] }>("/datasets");
  const active = data?.items.find((d) => d.is_active);
  if (!active) return null;
  const src = SOURCE_LABEL[active.source];
  return (
    <Link href="/app/data" className="hidden items-center gap-2 rounded-md border border-ink-200 bg-white px-2.5 py-1 text-[12px] text-ink-600 hover:border-ink-300 lg:flex" title="Active dataset">
      <span className={cn("size-1.5 rounded-full", active.source === "upload" ? "bg-ok-600" : active.source === "synthetic" ? "bg-warn-600" : "bg-accent-500")} />
      <span className="max-w-[260px] truncate font-medium text-ink-800">{active.name}</span>
      <span className="text-ink-400">·</span>
      <span>{src?.label ?? active.source}</span>
    </Link>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) router.replace(`/login?next=${encodeURIComponent(path)}`);
  }, [loading, user, router, path]);
  useEffect(() => setOpen(false), [path]);

  if (loading || !user) {
    return (
      <div className="flex min-h-screen">
        <div className="hidden w-64 bg-ink-900 lg:block" />
        <div className="flex-1 space-y-4 p-8">
          <Skeleton className="h-8 w-64" />
          <div className="grid grid-cols-4 gap-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>
          <Skeleton className="h-80" />
        </div>
      </div>
    );
  }

  const current = ALL.find((n) => (n.href === "/app" ? path === "/app" : path.startsWith(n.href)));

  const nav = (
    <nav className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 pb-4" aria-label="Main">
      {SECTIONS.map((sec) => (
        <div key={sec.label}>
          <p className="px-3 pb-1.5 text-[10.5px] font-semibold uppercase tracking-[0.12em] text-ink-500">{sec.label}</p>
          <div className="flex flex-col gap-0.5">
            {sec.items.map(({ href, label, icon: Icon }) => {
              const active = current?.href === href;
              return (
                <Link key={href} href={href} aria-current={active ? "page" : undefined}
                  className={cn("group relative flex items-center gap-3 rounded-md px-3 py-2 text-[13.5px] font-medium transition-colors",
                    active ? "bg-white/[0.08] text-white" : "text-ink-400 hover:bg-white/[0.04] hover:text-ink-100")}>
                  {active && <span className="absolute inset-y-1.5 left-0 w-0.5 rounded-full bg-accent-400" />}
                  <Icon className={cn("size-4", active ? "text-accent-400" : "text-ink-500 group-hover:text-ink-300")} aria-hidden />
                  {label}
                </Link>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );

  const sidebarFooter = (
    <div className="mx-3 mb-3 rounded-lg border border-white/[0.06] bg-white/[0.03] p-3">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-500">Method</p>
      <p className="mt-1 text-[12px] leading-snug text-ink-400">Distribution-free safety stock · rolling-origin backtests · MILP (HiGHS)</p>
    </div>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-white/[0.04] bg-gradient-to-b from-ink-900 to-ink-950 lg:flex">
        <div className="flex h-16 items-center px-6"><Link href="/"><Logo light /></Link></div>
        {nav}
        {sidebarFooter}
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true">
          <div className="absolute inset-0 bg-ink-950/60" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-72 flex-col bg-ink-900">
            <div className="flex h-16 items-center justify-between px-5">
              <Logo light />
              <button onClick={() => setOpen(false)} aria-label="Close menu" className="text-ink-300"><X className="size-5" /></button>
            </div>
            {nav}
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-ink-200 bg-white/85 px-4 backdrop-blur-md sm:px-6 lg:px-8">
          <button className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="size-5 text-ink-700" /></button>
          <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-[13px]">
            <span className="hidden text-ink-400 sm:inline">Workspace</span>
            <span className="hidden text-ink-300 sm:inline">/</span>
            <span className="truncate font-medium text-ink-800">{current?.label ?? "OptiStock AI"}</span>
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <DatasetChip />
            {user.organization.is_demo && <Badge tone="warn" className="hidden sm:inline-flex">Demo</Badge>}
            <AccountMenu />
          </div>
        </header>
        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <div className="mx-auto max-w-[1400px] animate-in" key={path}>{children}</div>
        </main>
        <footer className="border-t border-ink-200 px-8 py-4 text-[11.5px] text-ink-400">
          OptiStock AI · decisions computed from your data; simulated costs use the stated assumptions · UCI data © Chen (2015), CC BY 4.0
        </footer>
      </div>
      <JudgeTour />
    </div>
  );
}

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider>
      <Shell>{children}</Shell>
    </AuthProvider>
  );
}
