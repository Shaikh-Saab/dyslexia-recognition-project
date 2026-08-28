import { useEffect, useState } from "react";
import { usePrefersReducedMotion } from "../../hooks/usePrefersReducedMotion";
import type { LLMRiskLevel } from "../../types/assessment";
import { cn } from "../../lib/utils";

const SEGMENT_COUNT = 10;
const FILL_INTERVAL_MS = 42;

interface IndicatorBandProps {
  score: number;
  verdict: LLMRiskLevel;
  loading?: boolean;
}

// Replaces ConfidenceMeter (a percentage bar) -- Hard Constraint #3 bans any
// score gauge/dial/ring/percentage circle because the score is uncalibrated
// and not a probability. Ten ascending segments plus the raw integer in
// monospace, always paired -- never shown alone -- so nothing here reads as
// a confidence meter.
export function IndicatorBand({ score, verdict, loading = false }: IndicatorBandProps) {
  const prefersReducedMotion = usePrefersReducedMotion();
  const filledCount = Math.round(score / 10);
  const [visibleCount, setVisibleCount] = useState(prefersReducedMotion || loading ? filledCount : 0);

  useEffect(() => {
    if (prefersReducedMotion || loading) {
      setVisibleCount(filledCount);
      return;
    }
    setVisibleCount(0);
    const timers = Array.from({ length: filledCount }, (_, i) =>
      setTimeout(() => setVisibleCount(i + 1), (i + 1) * FILL_INTERVAL_MS),
    );
    return () => timers.forEach(clearTimeout);
  }, [filledCount, prefersReducedMotion, loading]);

  if (loading) {
    return (
      <div className="flex items-end gap-[2px]" aria-hidden="true">
        {Array.from({ length: SEGMENT_COUNT }, (_, i) => (
          <div key={i} className="w-1 animate-pulse rounded-[1px] bg-raised" style={{ height: `${5 + i * 1.15}px` }} />
        ))}
      </div>
    );
  }

  // Insufficient evidence gets a muted reading, not a confident one --
  // still no colour standing in for a diagnosis, just dimmer ink.
  const filledColor = verdict === "insufficient_evidence" ? "bg-ink-3" : "bg-ink-2";

  return (
    <div className="flex items-center gap-2.5">
      <div className="flex items-end gap-[2px]" role="img" title={`${score} of 100, uncalibrated`}>
        {Array.from({ length: SEGMENT_COUNT }, (_, i) => (
          <div
            key={i}
            className={cn("w-1 rounded-[1px] transition-colors", i < visibleCount ? filledColor : "bg-line")}
            style={{ height: `${5 + i * 1.15}px` }}
          />
        ))}
      </div>
      <span className="font-mono text-small text-ink">{score}</span>
    </div>
  );
}
