import type { IndicatorDetail } from "../../types/assessment";

export function IndicatorList({ indicators, title }: { indicators: IndicatorDetail[]; title: string }) {
  if (indicators.length === 0) return null;

  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold text-slate-700">{title}</h3>
      <ul className="space-y-2">
        {indicators.map((indicator) => (
          <li key={indicator.name} className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-slate-700">{indicator.name.replace(/_/g, " ")}</span>
              {indicator.value !== null && (
                <span className="text-xs text-slate-400">value: {indicator.value.toFixed(3)}</span>
              )}
            </div>
            <p className="mt-1 text-xs text-slate-500">{indicator.description}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
