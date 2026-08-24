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
        className="w-full rounded-lg border border-border bg-surface p-3 text-sm text-text-primary focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/30"
      />
      <p className={`mt-1 text-right text-xs ${isNearLimit ? "text-warning-text" : "text-text-muted"}`}>
        {value.length} / {MAX_CHARS} characters
      </p>
    </div>
  );
}
