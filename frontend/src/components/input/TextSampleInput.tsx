interface TextSampleInputProps {
  value: string;
  onChange: (text: string) => void;
}

const MAX_CHARS = 20_000;

export function TextSampleInput({ value, onChange }: TextSampleInputProps) {
  const isNearLimit = value.length > MAX_CHARS * 0.9;

  return (
    <div>
      <textarea
        value={value}
        onChange={(e) => onChange(e.target.value.slice(0, MAX_CHARS))}
        rows={8}
        aria-label="Written text sample"
        placeholder="Paste or type a writing sample here (e.g. a short passage the student wrote)..."
        className="w-full rounded-lg border border-line bg-surface p-3 text-sm text-ink focus:border-sig focus:outline-none focus:ring-2 focus:ring-sig/30"
      />
      {/* 2026-08-31: this used to compare text-ink-3 against text-text-muted
          -- two names for the identical aliased colour, so "near the
          limit" has never actually looked different from normal since
          this component was written. Given a real distinct treatment now:
          text-flag, the same "needs your attention" accent used
          everywhere else in this app for a real, actionable condition
          (see docs/progress.md's colour-vocabulary entry) -- approaching a
          hard cutoff genuinely qualifies, and it isn't a verdict on
          anything about a child, so it doesn't collide with flag's other
          reserved meaning (sample-quality problems). */}
      <p className={`mt-1 text-right text-xs ${isNearLimit ? "text-flag" : "text-ink-3"}`}>
        {value.length} / {MAX_CHARS} characters
      </p>
    </div>
  );
}
