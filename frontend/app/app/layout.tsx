"use client";

import { BarChart3, Boxes, Database, FlaskConical, LayoutDashboard, LineChart, LogOut, Menu, Sigma, Workflow, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import { Badge, Skeleton } from "@/components/ui";
import { AuthProvider, useAuth } from "@/hooks/useAuth";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/app", label: "Dashboard", icon: LayoutDashboard },
  { href: "/app/forecasting", label: "Demand Forecasting", icon: LineChart },
  { href: "/app/inventory", label: "Inventory Planning", icon: Boxes },
  { href: "/app/optimization", label: "Optimization Lab", icon: Sigma },
  { href: "/app/simulation", label: "Policy Simulator", icon: Workflow },
  { href: "/app/research", label: "Research & Evidence", icon: FlaskConical },
  { href: "/app/data", label: "Data Management", icon: Database },
];

function Shell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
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

  const nav = (
    <nav className="flex flex-1 flex-col gap-0.5 px-3" aria-label="Main">
      {NAV.map(({ href, label, icon: Icon }) => {
        const active = href === "/app" ? path === "/app" : path.startsWith(href);
        return (
          <Link key={href} href={href} className={cn("flex items-center gap-3 rounded-md px-3 py-2 text-[13.5px] font-medium transition-colors", active ? "bg-white/10 text-white" : "text-ink-400 hover:bg-white/5 hover:text-ink-100")}>
            <Icon className={cn("size-4", active ? "text-accent-400" : "")} aria-hidden />
            {label}
          </Link>
        );
      })}
    </nav>
  );

  const footer = (
    <div className="border-t border-white/10 p-4">
      <div className="mb-3 min-w-0">
        <p className="truncate text-[13px] font-medium text-ink-100">{user.organization.name}</p>
        <p className="truncate text-[12px] text-ink-500">{user.role === "demo" ? "Isolated demo workspace" : user.email}</p>
      </div>
      <button onClick={async () => { await logout(); router.replace("/"); }} className="flex items-center gap-2 text-[13px] text-ink-400 hover:text-white">
        <LogOut className="size-4" aria-hidden /> Sign out
      </button>
    </div>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col bg-gradient-to-b from-ink-900 to-ink-950 lg:flex">
        <div className="flex h-16 items-center px-6"><Link href="/"><Logo light /></Link></div>
        {nav}
        {footer}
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
            {footer}
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-ink-200 bg-white/90 px-4 backdrop-blur sm:px-6 lg:px-8">
          <button className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="size-5 text-ink-700" /></button>
          <div className="flex items-center gap-2 text-[13px] text-ink-500">
            <BarChart3 className="size-4 text-accent-600" aria-hidden />
            <span className="hidden sm:inline">Intelligent Inventory. Mathematical Decisions.</span>
          </div>
          <div className="ml-auto flex items-center gap-2">
            {user.organization.is_demo && <Badge tone="warn">Demo mode · public UCI data</Badge>}
          </div>
        </header>
        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <div className="mx-auto max-w-[1400px] animate-in">{children}</div>
        </main>
      </div>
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
