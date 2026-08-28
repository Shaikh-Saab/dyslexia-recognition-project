import type { LLMRiskLevel } from "../types/assessment";

export interface VerdictLabel {
  label: string;
  note: string;
}

// The one place risk_level (the real, unchanged API/DB enum) maps to
// display text. Every surface that shows a verdict imports from here --
// never a second mapping, never a per-component switch statement. No
// colour is attached to any entry: verdicts are stated in words only
// (Hard Constraint #2), so this is a plain string lookup, not a style map.
const VERDICT_LABELS: Record<LLMRiskLevel, VerdictLabel> = {
  insufficient_evidence: { label: "Insufficient evidence", note: "Sample could not be analysed" },
  low: { label: "Few indicators", note: "No follow-up flagged" },
  moderate: { label: "Some indicators", note: "Consider a second sample" },
  high: { label: "Multiple indicators", note: "Referral discussion suggested" },
};

export function getVerdictLabel(verdict: LLMRiskLevel): VerdictLabel {
  return VERDICT_LABELS[verdict];
}
