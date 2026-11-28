"use client";

import { Download, KeyRound, LogOut, ShieldCheck, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Badge, Button, Card, CardBody, CardHeader, ErrorState, Field, Input, Notice, PageHeader } from "@/components/ui";
import { useAuth } from "@/hooks/useAuth";
import { api, ApiError, downloadUrl } from "@/lib/api";

export default function SettingsPage() {
  const { user } = useAuth();
  const demo = user?.role === "demo";
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [pwMsg, setPwMsg] = useState<string | null>(null);
  const [pwErr, setPwErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirm, setConfirm] = useState("");
  const [delPw, setDelPw] = useState("");
  const [delErr, setDelErr] = useState<ApiError | null>(null);
  const [outErr, setOutErr] = useState<ApiError | null>(null);

  if (!user) return null;
  return (
    <>
      <PageHeader eyebrow="Account" title="Settings & privacy" description={<>Your data belongs to you: download it, or delete it permanently, at any time. See the <Link href="/privacy" className="text-accent-600 hover:underline">privacy notice</Link>.</>} />
      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Account" />
          <CardBody className="space-y-2 text-[14px] text-ink-700">
            <p><span className="text-ink-500">Workspace:</span> {user.organization.name} {demo && <Badge tone="warn">temporary demo</Badge>}</p>
            <p><span className="text-ink-500">Signed in as:</span> {demo ? "demo user (no e-mail stored)" : user.email}</p>
            <p><span className="text-ink-500">Role:</span> {user.role}</p>
            {demo && <Notice className="mt-3">This demo workspace and everything in it is deleted automatically after 24 hours.</Notice>}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Download my data" description="Everything stored for this workspace (account, products, settings, daily sales, runs) as one JSON file." />
          <CardBody>
            <a href={downloadUrl("/auth/export")} data-testid="export-data"><Button variant="outline"><Download /> Download my data</Button></a>
            <p className="mt-3 text-[12.5px] text-ink-500">Uploaded files and their transaction lines (including customer IDs) are never stored, so they are not in the download.</p>
          </CardBody>
        </Card>

        {!demo && (
          <Card>
            <CardHeader title="Change password" description="Other devices are signed out when the password changes." />
            <CardBody>
              <form className="space-y-3" onSubmit={async (e) => {
                e.preventDefault(); setBusy("pw"); setPwErr(null); setPwMsg(null);
                try { await api("/auth/change-password", { method: "POST", json: { current_password: cur, new_password: next } }); setPwMsg("Password changed. Other sessions were signed out."); setCur(""); setNext(""); }
                catch (err) { setPwErr(err as ApiError); } finally { setBusy(null); }
              }}>
                <Field label="Current password" htmlFor="cur"><Input id="cur" type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} /></Field>
                <Field label="New password" htmlFor="new" hint="At least 10 characters with an uppercase letter and a digit; common passwords are refused."><Input id="new" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} /></Field>
                {pwErr && <ErrorState error={pwErr} />}
                {pwMsg && <Notice>{pwMsg}</Notice>}
                <Button type="submit" loading={busy === "pw"} disabled={!cur || next.length < 10}><KeyRound /> Change password</Button>
              </form>
            </CardBody>
          </Card>
        )}

        <Card>
          <CardHeader title="Sign out everywhere" description="Ends every session on every device, including this one. Use it if you think someone else has access." />
          <CardBody>
            {outErr && <div className="mb-3"><ErrorState error={outErr} /></div>}
            <Button variant="outline" loading={busy === "out"} onClick={async () => {
              setBusy("out"); setOutErr(null);
              try { await api("/auth/logout-all", { method: "POST" }); window.location.replace("/login"); }
              catch (err) { setOutErr(err as ApiError); setBusy(null); }
            }}><LogOut /> Sign out everywhere</Button>
          </CardBody>
        </Card>

        {(user.role === "owner" || demo) && (
          <Card className="border-risk-600/30 xl:col-span-2">
            <CardHeader title={<span className="text-risk-600">Delete workspace</span>} description="Permanently deletes this workspace and everything in it: users, datasets, sales history, settings, forecasts and simulations. This cannot be undone." />
            <CardBody>
              <form className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end" onSubmit={async (e) => {
                e.preventDefault(); setBusy("del"); setDelErr(null);
                try { await api("/auth/account", { method: "DELETE", json: { confirm, password: delPw } }); window.location.replace("/"); }
                catch (err) { setDelErr(err as ApiError); setBusy(null); }
              }}>
                <Field label='Type "DELETE" to confirm' htmlFor="confirm"><Input id="confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="off" /></Field>
                {!demo ? <Field label="Your password" htmlFor="delpw"><Input id="delpw" type="password" autoComplete="current-password" value={delPw} onChange={(e) => setDelPw(e.target.value)} /></Field> : <div className="hidden sm:block" />}
                <button type="submit" disabled={confirm !== "DELETE" || (!demo && !delPw) || busy === "del"} data-testid="delete-workspace"
                  className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-risk-600 px-4 text-sm font-medium text-white hover:bg-risk-600/90 disabled:opacity-40">
                  <Trash2 className="size-4" aria-hidden /> Delete permanently
                </button>
              </form>
              {delErr && <div className="mt-3"><ErrorState error={delErr} /></div>}
            </CardBody>
          </Card>
        )}
      </div>
      <p className="mt-6 flex items-center gap-2 text-[12.5px] text-ink-500"><ShieldCheck className="size-4 text-ok-600" aria-hidden /> Passwords are stored as Argon2id hashes; sessions use HttpOnly, Secure cookies; every request is checked against your workspace on the server.</p>
    </>
  );
}
