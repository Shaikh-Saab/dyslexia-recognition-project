import { CircularCarousel } from "../ui/carousel/circular-carousel";
import type { IndicatorDetail } from "../../types/assessment";

export function IndicatorList({ indicators, title }: { indicators: IndicatorDetail[]; title: string }) {
  if (indicators.length === 0) return null;

  const items = indicators.map((indicator) => ({
    id: indicator.name,
    title: indicator.name.replace(/_/g, " "),
    description: indicator.description,
    tag: indicator.value !== null ? `value: ${indicator.value.toFixed(3)}` : undefined,
  }));

  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold text-text-secondary">{title}</h3>
      <div className="rounded-xl border border-border bg-background px-4 py-8">
        <CircularCarousel items={items} autoPlayInterval={5000} />
      </div>
    </div>
  );
}
