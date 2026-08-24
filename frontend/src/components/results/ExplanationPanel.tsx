export function ExplanationPanel({ explanation }: { explanation: string }) {
  return (
    <div className="rounded-lg border border-accent/30 bg-accent/10 p-4">
      <h3 className="mb-1 text-sm font-semibold text-text-primary">Explanation</h3>
      <p className="text-sm text-text-secondary">{explanation}</p>
    </div>
  );
}
