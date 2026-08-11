import type { RiskLevel } from "../../types/assessment";

const STYLES: Record<RiskLevel, string> = {
  low: "bg-emerald-100 text-emerald-800 border-emerald-300",
  moderate: "bg-amber-100 text-amber-800 border-amber-300",
  high: "bg-red-100 text-red-800 border-red-300",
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
