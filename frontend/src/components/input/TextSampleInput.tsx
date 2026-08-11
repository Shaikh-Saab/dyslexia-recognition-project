interface TextSampleInputProps {
  value: string;
  onChange: (text: string) => void;
}

const MAX_CHARS = 20_000;

export function TextSampleInput({ value, onChange }: TextSampleInputProps) {
  return (
    <div>
      <textarea
        value={value}
        onChange={(e) => onChange(e.target.value.slice(0, MAX_CHARS))}
        rows={8}
        placeholder="Paste or type a writing sample here (e.g. a short passage the student wrote)..."
        className="w-full rounded-lg border border-slate-300 p-3 text-sm text-slate-800 focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100"
      />
      <p className="mt-1 text-right text-xs text-slate-400">
        {value.length} / {MAX_CHARS} characters
      </p>
    </div>
  );
}
