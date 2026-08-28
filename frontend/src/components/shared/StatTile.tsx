import { useEffect, useState } from "react";
import { usePrefersReducedMotion } from "../../hooks/usePrefersReducedMotion";

interface StatTileProps {
  label: string;
  value: number;
  caption: string;
  loading?: boolean;
}

const COUNT_DURATION_MS = 950;

function easeOutCubic(t: number): number {
  return 1 - Math.pow(1 - t, 3);
}

// Zero is a real, honest value here, not an empty state to hide -- a
// brand-new account renders "00" with its normal caption rather than
// disappearing or showing placeholder text (Phase 3B: "Do not hide them").
export function StatTile({ label, value, caption, loading = false }: StatTileProps) {
  const prefersReducedMotion = usePrefersReducedMotion();
  const [displayValue, setDisplayValue] = useState(prefersReducedMotion ? value : 0);

  useEffect(() => {
    if (prefersReducedMotion || loading) {
      setDisplayValue(value);
      return;
    }
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / COUNT_DURATION_MS);
      setDisplayValue(Math.round(value * easeOutCubic(progress)));
      if (progress < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, prefersReducedMotion, loading]);

  if (loading) {
    return (
      <div className="flex flex-col gap-2 bg-surface p-4" aria-hidden="true">
        <div className="h-[10.5px] w-16 animate-pulse rounded-[2px] bg-raised" />
        <div className="h-[27px] w-12 animate-pulse rounded-[2px] bg-raised" />
        <div className="h-[12.5px] w-24 animate-pulse rounded-[2px] bg-raised" />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-1 bg-surface p-4">
      <span className="eyebrow">{label}</span>
      <span className="font-mono text-[27px] font-medium text-ink">{String(displayValue).padStart(2, "0")}</span>
      <span className="text-hint text-ink-3">{caption}</span>
    </div>
  );
}
