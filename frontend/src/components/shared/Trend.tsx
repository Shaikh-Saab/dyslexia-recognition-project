import { useEffect, useId, useState } from "react";
import { usePrefersReducedMotion } from "../../hooks/usePrefersReducedMotion";

export interface TrendPoint {
  label: string;
  value: number;
}

interface TrendProps {
  data: TrendPoint[];
  loading?: boolean;
}

const VIEWBOX_WIDTH = 560;
const VIEWBOX_HEIGHT = 130;
const REVEAL_DURATION_MS = 1250;

function buildPath(points: { x: number; y: number }[]): string {
  return points.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(" ");
}

// get_weekly_trend() always returns exactly 12 rows (generate_series fills
// in zero-submission weeks), so an empty *array* never happens for a real
// account -- the meaningful "no data" signal is every value being zero,
// which is what gates the empty state below, not data.length === 0.
export function Trend({ data, loading = false }: TrendProps) {
  const prefersReducedMotion = usePrefersReducedMotion();
  const gradientId = useId();
  const total = data.reduce((sum, p) => sum + p.value, 0);
  const [revealCount, setRevealCount] = useState(prefersReducedMotion ? data.length : 0);

  useEffect(() => {
    if (prefersReducedMotion || loading || total === 0) {
      setRevealCount(data.length);
      return;
    }
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / REVEAL_DURATION_MS);
      // Progressive point reveal, not stroke-dashoffset -- a dashoffset
      // animation that fails to start leaves the whole chart invisible;
      // slicing the point array degrades to "chart present, mid-reveal" at
      // worst.
      setRevealCount(Math.ceil(data.length * progress));
      if (progress < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [data.length, prefersReducedMotion, loading, total]);

  if (loading) {
    return <div className="h-[130px] w-full animate-pulse rounded-card bg-raised" aria-hidden="true" />;
  }

  if (total === 0) {
    return (
      <div className="flex h-[130px] w-full flex-col items-center justify-center text-center">
        <p className="text-body text-ink-2">No submissions yet.</p>
        <p className="mt-1 text-hint text-ink-3">The chart appears once screenings start coming in.</p>
      </div>
    );
  }

  const maxValue = Math.max(...data.map((p) => p.value)) * 1.25;
  const points = data.map((p, i) => ({
    x: (i / Math.max(1, data.length - 1)) * VIEWBOX_WIDTH,
    y: VIEWBOX_HEIGHT - (p.value / maxValue) * VIEWBOX_HEIGHT,
  }));
  const visiblePoints = points.slice(0, revealCount);
  const linePath = buildPath(visiblePoints);
  const areaPath =
    visiblePoints.length > 0
      ? `${linePath} L${visiblePoints[visiblePoints.length - 1]!.x.toFixed(2)},${VIEWBOX_HEIGHT} L${visiblePoints[0]!.x.toFixed(2)},${VIEWBOX_HEIGHT} Z`
      : "";

  return (
    <svg viewBox={`0 0 ${VIEWBOX_WIDTH} ${VIEWBOX_HEIGHT}`} className="w-full" role="img" aria-label="Submissions trend">
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="var(--color-sig)" stopOpacity="0.3" />
          <stop offset="100%" stopColor="var(--color-sig)" stopOpacity="0" />
        </linearGradient>
      </defs>
      {areaPath && <path d={areaPath} fill={`url(#${gradientId})`} stroke="none" />}
      <path
        d={linePath}
        fill="none"
        stroke="var(--color-sig)"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {visiblePoints.map((p, i) => (
        <circle
          key={i}
          cx={p.x}
          cy={p.y}
          r="2.4"
          fill="var(--color-base)"
          stroke="var(--color-pulse)"
          strokeWidth="1.4"
        />
      ))}
    </svg>
  );
}
