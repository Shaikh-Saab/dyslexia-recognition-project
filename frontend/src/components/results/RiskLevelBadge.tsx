import { getVerdictLabel } from "../../lib/verdictLabels";
import type { RiskLevel } from "../../types/assessment";

// Verdicts are stated in words only -- no color-codes a verdict badge,
// since color implying severity is exactly what a screening tool must not
// do. Same neutral treatment for every level, permanently -- IndicatorBand
// is the visual differentiator alongside this label text; do not
// reintroduce color coding here even so.
const BADGE_STYLE = "bg-raised text-ink border-line";

export function RiskLevelBadge({ level }: { level: RiskLevel }) {
  // getVerdictLabel() is the one verdict-label mapping in the codebase --
  // RiskLevel ('low'|'moderate'|'high') is a strict subset of LLMRiskLevel,
  // so it's assignable without a cast.
  const { label } = getVerdictLabel(level);
  return (
    <span className={`inline-block rounded-full border px-4 py-1.5 text-sm font-semibold ${BADGE_STYLE}`}>
      {label}
    </span>
  );
}
