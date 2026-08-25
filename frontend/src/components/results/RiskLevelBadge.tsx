import type { RiskLevel } from "../../types/assessment";

// Verdicts are stated in words only -- no color-codes a verdict badge,
// since color implying severity is exactly what a screening tool must not
// do. Same neutral treatment for every level, permanently -- when
// IndicatorBand lands (Phase 5) it becomes the visual differentiator
// alongside this label text; do not reintroduce color coding here even
// then. Superseded outright by ResultCard's text-only verdict block once
// that lands (Phase 5/6).
const BADGE_STYLE = "bg-raised text-ink border-line";

// TODO(Phase 6): swap these for the copy-deck labels ("Few indicators" /
// "Some indicators" / "Multiple indicators") once the verdict-label
// mapping is applied across the result surfaces.
const LABELS: Record<RiskLevel, string> = {
  low: "Low Risk",
  moderate: "Moderate Risk",
  high: "High Risk",
};

export function RiskLevelBadge({ level }: { level: RiskLevel }) {
  return (
    <span className={`inline-block rounded-full border px-4 py-1.5 text-sm font-semibold ${BADGE_STYLE}`}>
      {LABELS[level]}
    </span>
  );
}
