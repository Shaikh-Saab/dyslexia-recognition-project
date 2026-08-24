import type { RiskLevel } from "../../types/assessment";

const STYLES: Record<RiskLevel, string> = {
  low: "bg-risk-low-bg text-risk-low-text border-risk-low-border",
  moderate: "bg-warning-bg text-warning-text border-warning-border",
  high: "bg-risk-high-bg text-risk-high-text border-risk-high-border",
};

const LABELS: Record<RiskLevel, string> = {
  low: "Low Risk",
  moderate: "Moderate Risk",
  high: "High Risk",
};

export function RiskLevelBadge({ level }: { level: RiskLevel }) {
  return (
    <span className={`inline-block rounded-full border px-4 py-1.5 text-sm font-semibold ${STYLES[level]}`}>
      {LABELS[level]}
    </span>
  );
}
