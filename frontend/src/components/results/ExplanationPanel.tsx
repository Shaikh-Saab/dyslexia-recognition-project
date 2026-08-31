export function ExplanationPanel({ explanation }: { explanation: string }) {
  return (
    <div className="rounded-lg border border-sig/30 bg-sig/10 p-4">
      <h3 className="mb-1 text-sm font-semibold text-ink">Explanation</h3>
      <p className="text-sm text-ink-2">{explanation}</p>
    </div>
  );
}
