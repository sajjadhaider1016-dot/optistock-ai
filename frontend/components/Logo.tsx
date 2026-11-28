export function Logo({ className = "", light = false }: { className?: string; light?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-2 ${className}`}>
      <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden>
        <rect x="2" y="13" width="4.5" height="9" rx="1" fill={light ? "#748ffc" : "#3654d8"} />
        <rect x="9.75" y="7" width="4.5" height="15" rx="1" fill={light ? "#a5b4fc" : "#4c6ef5"} />
        <rect x="17.5" y="2" width="4.5" height="20" rx="1" fill={light ? "#e0e7ff" : "#0b1220"} />
      </svg>
      <span className={`text-[15px] font-semibold tracking-tight ${light ? "text-white" : "text-ink-900"}`}>
        OptiStock <span className={light ? "text-accent-400" : "text-accent-600"}>AI</span>
      </span>
    </span>
  );
}
