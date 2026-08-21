import { useState } from "react";
import { postHandwritingLlm } from "../api/client";
import { Button } from "../components/common/Button";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { Spinner } from "../components/common/Spinner";
import { ImageUploader } from "../components/input/ImageUploader";
import { VisionResultPanel } from "../components/results/VisionResultPanel";
import type { LLMVisionAssessment } from "../types/assessment";

export function ExperimentalLlmAssessmentPage() {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<LLMVisionAssessment | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const response = await postHandwritingLlm(file);
      setResult(response);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto flex max-w-2xl flex-1 flex-col gap-6 px-6 py-12">
      <div className="rounded-lg border-2 border-dashed border-purple-300 bg-purple-50 p-4 text-purple-900">
        <p className="text-sm font-bold uppercase tracking-wide">Experimental AI Assessment</p>
        <p className="mt-1 text-sm">
          This page is a research experiment (Phase 7), separate from the main assessment flow. It is{" "}
          <strong>not a medical diagnosis</strong>. Unlike the main handwriting analysis, this pathway sends your
          uploaded image to an external third-party AI provider (Google Gemini) for processing -- it is not
          processed locally.
        </p>
      </div>

      <div>
        <h1 className="text-2xl font-bold text-slate-900">LLM Vision Handwriting Assessment</h1>
        <p className="mt-1 text-sm text-slate-500">
          Upload a handwriting sample to get an AI-generated preliminary screening signal from a general-purpose
          multimodal model, for comparison against the main CNN-based assessment.
        </p>
      </div>

      <ImageUploader file={file} onChange={setFile} />

      <Button onClick={handleSubmit} disabled={!file || loading}>
        {loading ? "Analyzing..." : "Run experimental assessment"}
      </Button>

      {loading && (
        <div className="flex justify-center py-6">
          <Spinner />
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={handleSubmit} />}

      {result && <VisionResultPanel result={result} />}
    </div>
  );
}
