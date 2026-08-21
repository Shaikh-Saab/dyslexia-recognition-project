import { ConfidenceMeter } from "./ConfidenceMeter";
import type { LLMRiskLevel, LLMVisionAssessment } from "../../types/assessment";

const RISK_STYLES: Record<LLMRiskLevel, string> = {
  low: "bg-emerald-100 text-emerald-800 border-emerald-300",
  moderate: "bg-amber-100 text-amber-800 border-amber-300",
  high: "bg-red-100 text-red-800 border-red-300",
  insufficient_evidence: "bg-slate-100 text-slate-600 border-slate-300",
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
    return emptyText ? <p className="text-xs text-slate-400">{emptyText}</p> : null;
  }
  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold text-slate-700">{title}</h3>
      <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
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
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-800">Result</h2>
          <span className="text-xs text-slate-400">
            {result.provider} / {result.model_name}
          </span>
        </div>
        <LlmRiskBadge level={result.risk_level} />
        <p className="mt-2 text-xs text-slate-500">Model confidence: {result.confidence}</p>
        <div className="mt-3">
          <ConfidenceMeter value={result.risk_score} label="Preliminary risk score (uncalibrated, not a probability)" />
        </div>

        {!result.image_quality.adequate && (
          <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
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
          <StringList items={result.possible_indicators} title="Possible indicators" emptyText="None flagged." />
          <StringList items={result.limitations} title="Limitations" />
        </div>
      </section>

      <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
        {result.disclaimer.text}
      </div>
    </div>
  );
}
