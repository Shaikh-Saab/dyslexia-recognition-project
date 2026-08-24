import { ConfidenceMeter } from "./ConfidenceMeter";
import type { LLMRiskLevel, LLMVisionAssessment } from "../../types/assessment";

const RISK_STYLES: Record<LLMRiskLevel, string> = {
  low: "bg-risk-low-bg text-risk-low-text border-risk-low-border",
  moderate: "bg-warning-bg text-warning-text border-warning-border",
  high: "bg-risk-high-bg text-risk-high-text border-risk-high-border",
  insufficient_evidence: "bg-risk-neutral-bg text-risk-neutral-text border-risk-neutral-border",
};

const RISK_LABELS: Record<LLMRiskLevel, string> = {
  low: "Low Risk",
  moderate: "Moderate Risk",
  high: "High Risk",
  insufficient_evidence: "Insufficient Evidence",
};

function LlmRiskBadge({ level }: { level: LLMRiskLevel }) {
  return (
    <span className={`inline-block rounded-full border px-4 py-1.5 text-sm font-semibold ${RISK_STYLES[level]}`}>
      {RISK_LABELS[level]}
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
        <p className="mt-2 text-sm text-text-secondary">Model confidence: {result.confidence}</p>
        <div className="mt-3">
          <ConfidenceMeter value={result.risk_score} label="Preliminary risk score (uncalibrated, not a probability)" />
        </div>

        {!result.image_quality.adequate && (
          <div className="mt-3 rounded-lg border border-warning-border bg-warning-bg p-3 text-sm text-warning-text">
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

      <div className="rounded-lg border border-warning-border bg-warning-bg p-4 text-sm text-warning-text">
        {result.disclaimer.text}
      </div>
    </div>
  );
}
