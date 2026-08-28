import type { LLMConfidence } from "../../types/assessment";

// Displays model confidence only -- the low/moderate/high category the
// Gemini pathway returns (LLMVisionAssessment.confidence / Screening.
// confidence). Deliberately NOT a percentage or a filled bar: that was the
// actual Hard Constraint #3 violation this component used to commit (it
// rendered the uncalibrated risk_score as a proportional bar). risk_score
// now goes through IndicatorBand instead, paired with the raw integer in
// monospace -- never through here, and never on the same line as this
// value.
//
// The CNN/text pathway (ResultsPage.tsx, the standalone /results flow)
// returns a genuine 0-1 float instead of this categorical value and is
// displayed separately as plain percentage text, not through this
// component. These are two different kinds of value from two different
// pathways -- deliberately displayed differently, not an inconsistency to
// unify later.
const CONFIDENCE_LABELS: Record<LLMConfidence, string> = {
  low: "Low",
  moderate: "Moderate",
  high: "High",
};

// label="" omits the label and colon entirely (not just blanks the text) --
// for contexts like a table's own "Confidence" column header, where
// repeating the label on every row would be redundant.
export function ConfidenceMeter({ value, label = "Model confidence" }: { value: LLMConfidence; label?: string }) {
  return (
    <p className="text-small text-ink-2">
      {label && `${label}: `}
      <span className="font-medium text-ink">{CONFIDENCE_LABELS[value]}</span>
    </p>
  );
}
