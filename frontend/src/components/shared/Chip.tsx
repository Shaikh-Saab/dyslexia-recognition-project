import type { ReactNode } from "react";
import { cn } from "../../lib/utils";

export type ChipTone = "neutral" | "sig" | "pulse" | "flag" | "ghost";

// House rule (see docs/progress.md): colour may signal "needs your
// attention", never "good" or "bad". sig and flag are both attention
// colours (a status to act on, a sample-quality problem) -- neither is a
// verdict on a person or a record. neutral/ghost carry no colour at all,
// for a settled/expected state (active, reviewed) or a de-emphasized one
// (disabled) respectively -- distinguished from each other by weight
// (filled vs outlined), not hue, since inventing a second colour for
// "disabled" would just move the traffic-light problem rather than remove
// it. pulse is reserved for genuinely live/in-progress signals (the model-
// ready dot, an animation in flight) -- not a resting status value, even a
// positive-sounding one; that distinction is exactly what "Reviewed" and
// "active" got wrong before this rule was written down.
const TONE_CLASSES: Record<ChipTone, string> = {
  neutral: "bg-raised text-ink-3",
  sig: "bg-sig-dim text-sig",
  pulse: "bg-pulse-dim text-pulse",
  flag: "bg-flag-dim text-flag",
  ghost: "border border-line text-ink-3",
};

export function Chip({ tone = "neutral", children }: { tone?: ChipTone; children: ReactNode }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-chip px-2 py-[3px] font-mono text-[10.5px] uppercase tracking-[0.06em]",
        TONE_CLASSES[tone],
      )}
    >
      {children}
    </span>
  );
}
