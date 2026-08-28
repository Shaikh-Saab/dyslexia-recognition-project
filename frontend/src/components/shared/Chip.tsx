import type { ReactNode } from "react";
import { cn } from "../../lib/utils";

export type ChipTone = "neutral" | "sig" | "pulse" | "flag";

// flag is reserved for sample-quality problems (Hard Constraint #2) --
// never use it to colour-code a verdict or anything about the child.
const TONE_CLASSES: Record<ChipTone, string> = {
  neutral: "bg-raised text-ink-3",
  sig: "bg-sig-dim text-sig",
  pulse: "bg-pulse-dim text-pulse",
  flag: "bg-flag-dim text-flag",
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
