"use client";

export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-3 p-8 text-center">
      <p className="text-[18px] font-semibold text-ink-900">Something went wrong</p>
      <p className="max-w-md text-[14px] text-ink-500">The page failed to render. {error.digest ? `Reference ${error.digest}.` : ""}</p>
      <button onClick={reset} className="rounded-md bg-accent-600 px-4 py-2 text-sm font-medium text-white">Try again</button>
    </div>
  );
}
