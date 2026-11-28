"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, PlayCircle } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Logo } from "@/components/Logo";
import { Button, Field, Input, Notice } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

export const loginSchema = z.object({
  email: z.string().email("Enter a valid email"),
  password: z.string().min(1, "Password is required"),
});

export const registerSchema = z.object({
  full_name: z.string().max(200).optional(),
  organization: z.string().min(2, "At least 2 characters").max(200),
  email: z.string().email("Enter a valid email"),
  password: z
    .string()
    .min(10, "At least 10 characters")
    .regex(/[A-Z]/, "Include an uppercase letter")
    .regex(/[0-9]/, "Include a digit"),
});

type LoginValues = z.infer<typeof loginSchema>;
type RegisterValues = z.infer<typeof registerSchema>;

function safeNext(n: string | null) {
  return n && n.startsWith("/app") ? n : "/app";
}

export function DemoButton({ className }: { className?: string }) {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className={className}>
      <Button
        variant="outline"
        className="w-full"
        loading={loading}
        data-testid="demo-button"
        onClick={async () => {
          setLoading(true);
          setErr(null);
          try {
            await api("/auth/demo", { method: "POST" });
            router.push("/app");
          } catch (e) {
            setErr((e as ApiError).message);
            setLoading(false);
          }
        }}
      >
        <PlayCircle /> Enter demo workspace
      </Button>
      {err && <p className="mt-2 text-[12px] text-risk-600">{err}</p>}
      <p className="mt-2 text-center text-[11.5px] leading-snug text-ink-400">
        Creates a private, temporary workspace with the public UCI Online Retail sample. No sign-up needed.
      </p>
    </div>
  );
}

export function AuthShell({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_1.1fr]">
      <div className="flex flex-col justify-center px-6 py-12 sm:px-12">
        <div className="mx-auto w-full max-w-sm">
          <Link href="/"><Logo /></Link>
          <h1 className="mt-10 text-[24px] font-semibold tracking-tight text-ink-900">{title}</h1>
          <p className="mt-1 text-[14px] text-ink-500">{subtitle}</p>
          <div className="mt-8">{children}</div>
        </div>
      </div>
      <div className="relative hidden overflow-hidden bg-ink-900 lg:block">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(76,110,245,0.25),transparent_60%)]" />
        <div className="relative flex h-full flex-col justify-end p-12 text-ink-300">
          <p className="font-mono text-[13px] leading-7 text-ink-400">
            Q* = √(2DS / H)
            <br />
            SS = z · √(L·σ²_d + d̄²·σ²_L)
            <br />
            ROP = Σ ŷ over lead time + SS
            <br />
            IP = on-hand + on-order − backorders
          </p>
          <p className="mt-6 max-w-md text-[15px] leading-relaxed text-ink-200">
            Every recommendation is a formula you can inspect, evaluated on held-out history before you trust it.
          </p>
        </div>
      </div>
    </div>
  );
}

function FieldError({ msg }: { msg?: string }) {
  return msg ? <p className="-mt-2 text-[12px] text-risk-600">{msg}</p> : null;
}

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [err, setErr] = useState<string | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<LoginValues>({ resolver: zodResolver(loginSchema) });
  return (
    <>
      <form
        noValidate
        className="space-y-4"
        onSubmit={handleSubmit(async (v) => {
          setErr(null);
          try {
            await api("/auth/login", { method: "POST", json: v });
            router.push(safeNext(params.get("next")));
          } catch (e) {
            setErr((e as ApiError).message);
          }
        })}
      >
        <Field label="Email" htmlFor="email"><Input id="email" type="email" autoComplete="email" {...register("email")} aria-invalid={!!errors.email} /></Field>
        <FieldError msg={errors.email?.message} />
        <Field label="Password" htmlFor="password"><Input id="password" type="password" autoComplete="current-password" {...register("password")} /></Field>
        <FieldError msg={errors.password?.message} />
        {err && <Notice tone="risk">{err}</Notice>}
        <Button type="submit" className="w-full" loading={isSubmitting}>Sign in <ArrowRight /></Button>
      </form>
      {params.get("reset") && <Notice className="mt-4">Password updated. Sign in with your new password; other sessions were signed out.</Notice>}
      <div className="my-6 flex items-center gap-3 text-[12px] text-ink-400"><span className="h-px flex-1 bg-ink-200" />or<span className="h-px flex-1 bg-ink-200" /></div>
      <DemoButton />
      <p className="mt-8 text-center text-[13px] text-ink-500">No account? <Link href="/register" className="font-medium text-accent-600 hover:underline">Create one</Link></p>
      <p className="mt-2 text-center text-[13px]"><Link href="/forgot-password" className="text-ink-500 hover:text-accent-600 hover:underline">Forgot your password?</Link></p>
    </>
  );
}

export function RegisterForm() {
  const router = useRouter();
  const [err, setErr] = useState<string | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<RegisterValues>({ resolver: zodResolver(registerSchema) });
  return (
    <>
      <form
        noValidate
        className="space-y-4"
        onSubmit={handleSubmit(async (v) => {
          setErr(null);
          try {
            await api("/auth/register", { method: "POST", json: v });
            router.push("/app/data");
          } catch (e) {
            setErr((e as ApiError).message);
          }
        })}
      >
        <Field label="Full name (optional)" htmlFor="full_name"><Input id="full_name" autoComplete="name" {...register("full_name")} /></Field>
        <Field label="Organization" htmlFor="organization"><Input id="organization" {...register("organization")} /></Field>
        <FieldError msg={errors.organization?.message} />
        <Field label="Work email" htmlFor="email"><Input id="email" type="email" autoComplete="email" {...register("email")} /></Field>
        <FieldError msg={errors.email?.message} />
        <Field label="Password" htmlFor="password" hint="At least 10 characters, with an uppercase letter and a digit. Stored as an Argon2id hash.">
          <Input id="password" type="password" autoComplete="new-password" {...register("password")} />
        </Field>
        <FieldError msg={errors.password?.message} />
        {err && <Notice tone="risk">{err}</Notice>}
        <Button type="submit" className="w-full" loading={isSubmitting}>Create workspace <ArrowRight /></Button>
        <p className="text-center text-[12px] text-ink-500">By creating a workspace you accept the <Link href="/privacy" className="text-accent-600 hover:underline">privacy notice</Link>. No ads, no trackers.</p>
      </form>
      <p className="mt-8 text-center text-[13px] text-ink-500">Have an account? <Link href="/login" className="font-medium text-accent-600 hover:underline">Sign in</Link></p>
    </>
  );
}

export function ForgotForm() {
  const [email, setEmail] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <form noValidate className="space-y-4" onSubmit={async (e) => {
      e.preventDefault();
      setErr(null);
      // read from the DOM so input typed before hydration is not lost
      const value = String(new FormData(e.currentTarget).get("email") ?? email).trim();
      if (!loginSchema.shape.email.safeParse(value).success) { setErr("Enter a valid email"); return; }
      setBusy(true);
      try { const r = await api<{ message: string }>("/auth/forgot-password", { method: "POST", json: { email: value } }); setMsg(r.message); }
      catch (e2) { setErr((e2 as ApiError).message); } finally { setBusy(false); }
    }}>
      <Field label="Email" htmlFor="email"><Input id="email" name="email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
      {err && <Notice tone="risk">{err}</Notice>}
      {msg && <Notice>{msg} The link is valid for 30 minutes.</Notice>}
      <Button type="submit" className="w-full" loading={busy}>Send reset link</Button>
      <p className="text-center text-[13px] text-ink-500"><Link href="/login" className="font-medium text-accent-600 hover:underline">Back to sign in</Link></p>
    </form>
  );
}

const resetSchema = z.object({ password: registerSchema.shape.password, confirm: z.string() }).refine((v) => v.password === v.confirm, { message: "Passwords do not match", path: ["confirm"] });

export function ResetForm() {
  const router = useRouter();
  const token = useSearchParams().get("token") ?? "";
  const [err, setErr] = useState<string | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof resetSchema>>({ resolver: zodResolver(resetSchema) });
  if (!token) return <Notice tone="risk">This page needs the link from the reset e-mail.</Notice>;
  return (
    <form noValidate className="space-y-4" onSubmit={handleSubmit(async (v) => {
      setErr(null);
      try { await api("/auth/reset-password", { method: "POST", json: { token, new_password: v.password } }); router.push("/login?reset=1"); }
      catch (e) { setErr((e as ApiError).message); }
    })}>
      <Field label="New password" htmlFor="password" hint="At least 10 characters, with an uppercase letter and a digit."><Input id="password" type="password" autoComplete="new-password" {...register("password")} /></Field>
      <FieldError msg={errors.password?.message} />
      <Field label="Confirm password" htmlFor="confirm"><Input id="confirm" type="password" autoComplete="new-password" {...register("confirm")} /></Field>
      <FieldError msg={errors.confirm?.message} />
      {err && <Notice tone="risk">{err}</Notice>}
      <Button type="submit" className="w-full" loading={isSubmitting}>Set new password</Button>
    </form>
  );
}
