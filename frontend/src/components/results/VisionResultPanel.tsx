import { getVerdictLabel } from "../../lib/verdictLabels";
import { ConfidenceMeter } from "../shared/ConfidenceMeter";
import { IndicatorBand } from "../shared/IndicatorBand";
import type { LLMRiskLevel, LLMVisionAssessment } from "../../types/assessment";

// Verdicts are stated in words only -- same neutral badge for every level,
// never color-coded by severity, permanently -- IndicatorBand (below) is
// the visual differentiator alongside this label text; do not reintroduce
// color coding here even so. Superseded outright by ResultCard's text-only
// verdict block for the dashboard; this component remains the standalone
// /results page's own presentation for the same API response shape.
const RISK_BADGE_STYLE = "bg-raised text-ink border-line";

function LlmRiskBadge({ level }: { level: LLMRiskLevel }) {
  // getVerdictLabel() is the one verdict-label mapping in the codebase --
  // this used to keep its own separate, outdated copy ("Low Risk" etc.).
  const { label } = getVerdictLabel(level);
  return (
    <span className={`inline-block rounded-full border px-4 py-1.5 text-sm font-semibold ${RISK_BADGE_STYLE}`}>
      {label}
    </span>
  );
}

function StringList({ items, title, emptyText }: { items: string[]; title: string; emptyText?: string }) {
  if (items.length === 0) {
    return emptyText ? <p className="text-sm text-text-muted">{emptyText}</p> : null;
  }
  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold text-text-primary">{title}</h3>
      <ul className="list-disc space-y-1 pl-5 text-sm text-text-secondary">
        {items.map((item, i) => (
          <li key={i}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

export function VisionResultPanel({ result }: { result: LLMVisionAssessment }) {
  return (
    <div className="flex flex-col gap-4">
      <section className="rounded-lg border border-border bg-surface p-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-text-primary">Result</h2>
          <span className="rounded-full border border-border bg-surface-elevated px-2.5 py-1 text-xs text-text-muted">
            {result.provider} / {result.model_name}
          </span>
        </div>
        <LlmRiskBadge level={result.risk_level} />

        {/* Two distinct values, kept visually distinct: the uncalibrated
            score goes through IndicatorBand with its own hint line; model
            confidence is a separate, plain-text categorical value below. */}
        <div className="mt-3">
          <IndicatorBand score={result.risk_score} verdict={result.risk_level} />
          <p className="mt-1 text-xs text-text-muted">Uncalibrated. Not a probability, and not comparable between pupils.</p>
        </div>
        <div className="mt-2">
          <ConfidenceMeter value={result.confidence} />
        </div>

        {!result.image_quality.adequate && (
          <div className="mt-3 rounded-lg border border-flag bg-flag-dim p-3 text-sm text-flag">
            <p className="font-semibold">Image quality flagged as inadequate</p>
            {result.image_quality.issues.length > 0 && (
              <ul className="mt-1 list-disc pl-4">
                {result.image_quality.issues.map((issue, i) => (
                  <li key={i}>{issue}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        <div className="mt-4 flex flex-col gap-4">
          <StringList items={result.observations} title="Observations" emptyText="No specific observations returned." />
          <div className="border-t border-border pt-4">
            <StringList items={result.possible_indicators} title="Possible indicators" emptyText="None flagged." />
          </div>
          <div className="border-t border-border pt-4">
            <StringList items={result.limitations} title="Limitations" />
          </div>
        </div>
      </section>

      <div className="rounded-lg border border-line bg-raised p-4 text-sm text-ink-2">
        {result.disclaimer.text}
      </div>
    </div>
  );
}
