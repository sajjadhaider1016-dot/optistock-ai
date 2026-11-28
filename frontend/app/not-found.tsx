import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-3 p-8 text-center">
      <p className="font-mono text-[13px] text-ink-400">404</p>
      <p className="text-[18px] font-semibold text-ink-900">Page not found</p>
      <Link href="/" className="text-[14px] font-medium text-accent-600 hover:underline">Back to home</Link>
    </div>
  );
}
