export function ExplanationPanel({ explanation }: { explanation: string }) {
  return (
    <div className="rounded-lg border border-indigo-100 bg-indigo-50 p-4">
      <h3 className="mb-1 text-sm font-semibold text-indigo-900">Explanation</h3>
      <p className="text-sm text-indigo-800">{explanation}</p>
    </div>
  );
}
