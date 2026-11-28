import Link from "next/link";
import { Logo } from "@/components/Logo";

export const metadata = { title: "Privacy notice" };

const SECTIONS: { h: string; body: React.ReactNode }[] = [
  {
    h: "Who we are",
    body: <p>OptiStock AI is a student project built for the CASPAM Digital Artifact Olympiad (CDAO 2027) at Bahauddin Zakariya University, Multan. It is not a commercial service. Questions about this notice: open an issue on the project’s <a href="https://github.com/sajjadhaider1016-dot/optistock-ai/issues" className="text-accent-600 hover:underline">GitHub page</a>.</p>,
  },
  {
    h: "What we store",
    body: (
      <ul className="list-disc space-y-1.5 pl-5">
        <li><b>Your account:</b> e-mail address, optional name, and workspace name. Your password is never stored, only an Argon2id hash of it.</li>
        <li><b>Your business data:</b> daily sales totals per product, product names and prices, and the stock levels, costs and supplier terms you enter, plus the forecasts and simulations you run.</li>
        <li><b>Not stored:</b> your uploaded file and its individual transaction lines, including any customer IDs. They are processed in memory to calculate daily totals, then discarded.</li>
        <li><b>Security log:</b> sign-in attempts and similar events, recorded only as one-way hashes (never your raw e-mail or IP address), deleted after 24 hours.</li>
      </ul>
    ),
  },
  {
    h: "What we do not do",
    body: <p>No advertising, no selling or sharing of your data, no analytics or tracking scripts, and no third-party cookies. The app sets one essential cookie: an encrypted-signature session cookie (HttpOnly, Secure) that keeps you signed in.</p>,
  },
  {
    h: "Who can see your data",
    body: <p>Only people signed in to your workspace. Every request is checked on the server against your workspace, and this is covered by automated tests. Demo workspaces are separate, temporary and contain only public data.</p>,
  },
  {
    h: "Where it is kept",
    body: <p>The app runs on Vercel (region: Oregon, USA) and the database on Neon PostgreSQL (AWS us-west-2). All traffic is encrypted in transit with HTTPS/TLS. These hosting providers may keep their own technical logs (for example IP addresses) under their own policies.</p>,
  },
  {
    h: "How long",
    body: <p>Demo workspaces are deleted automatically after 24 hours. Your own workspace is kept until you delete it. Security-log entries are deleted after 24 hours.</p>,
  },
  {
    h: "Your choices",
    body: (
      <ul className="list-disc space-y-1.5 pl-5">
        <li><b>Download</b> everything we hold about your workspace: <i>Settings → Download my data</i> (one JSON file).</li>
        <li><b>Correct</b> any value directly in the app.</li>
        <li><b>Delete</b> your workspace and all its data permanently: <i>Settings → Delete workspace</i>. This cannot be undone.</li>
        <li><b>Sign out of every device</b> at once: <i>Settings → Sign out everywhere</i>.</li>
      </ul>
    ),
  },
];

export default function PrivacyPage() {
  return (
    <div className="min-h-screen bg-ink-50">
      <header className="border-b border-ink-200 bg-white">
        <div className="mx-auto flex h-14 max-w-3xl items-center justify-between px-5">
          <Link href="/"><Logo /></Link>
          <Link href="/login" className="text-[13px] font-medium text-accent-600 hover:underline">Open the app</Link>
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-5 py-12">
        <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-accent-600">Privacy notice</p>
        <h1 className="mt-2 text-[30px] font-semibold tracking-tight text-ink-900">How OptiStock AI handles your data</h1>
        <p className="mt-3 text-[15px] leading-relaxed text-ink-600">Short version: we keep only what the app needs to work, nobody outside your workspace can see it, and you can download or delete it at any time.</p>
        <div className="mt-10 space-y-8">
          {SECTIONS.map((s) => (
            <section key={s.h}>
              <h2 className="text-[17px] font-semibold text-ink-900">{s.h}</h2>
              <div className="mt-2 text-[14.5px] leading-relaxed text-ink-700">{s.body}</div>
            </section>
          ))}
        </div>
        <p className="mt-12 text-[12px] text-ink-400">Last updated 28 November 2026.</p>
      </main>
    </div>
  );
}
