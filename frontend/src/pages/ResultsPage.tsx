import { useNavigate } from "react-router-dom";
import { Button } from "../components/common/Button";
import { ConfidenceMeter } from "../components/results/ConfidenceMeter";
import { ExplanationPanel } from "../components/results/ExplanationPanel";
import { IndicatorList } from "../components/results/IndicatorList";
import { RiskLevelBadge } from "../components/results/RiskLevelBadge";
import { VisionResultPanel } from "../components/results/VisionResultPanel";
import { useAssessmentContext } from "../context/AssessmentContext";
import type { AssessmentResult, LLMVisionAssessment } from "../types/assessment";

const MODEL_STATUS_LABELS: Record<string, string> = {
  untrained_backbone: "Untrained model (architecture demo only — not yet trained on real data)",
  pretrained_heuristic: "Pretrained embeddings + heuristic rules (not fine-tuned)",
  fine_tuned: "Fine-tuned on labeled data",
};

// Only LLMVisionAssessment (the /assess/vision response, used for image-only
// submissions) carries a `provider` field -- CombinedAssessmentResponse never
// does. Cheap, reliable runtime discriminant between the two result shapes.
function isVisionResult(result: AssessmentResult): result is LLMVisionAssessment {
  return "provider" in result;
}

export function ResultsPage() {
  const navigate = useNavigate();
  const { result, reset } = useAssessmentContext();

  if (!result) {
    return (
      <div className="mx-auto flex max-w-2xl flex-1 flex-col items-center justify-center px-6 py-16 text-center">
        <p className="text-slate-500">No result to show yet.</p>
        <Button className="mt-4" onClick={() => navigate("/input")}>
          Start an assessment
        </Button>
      </div>
    );
  }

  const handleStartOver = () => {
    reset();
    navigate("/");
  };

  if (isVisionResult(result)) {
    return (
      <div className="mx-auto flex max-w-2xl flex-1 flex-col gap-6 px-6 py-12">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Assessment Result</h1>
        </div>

        <VisionResultPanel result={result} />

        <Button variant="secondary" className="self-start" onClick={handleStartOver}>
          Start a new assessment
        </Button>
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-1 flex-col gap-6 px-6 py-12">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Assessment Result</h1>
        <div className="mt-3 flex items-center gap-3">
          <RiskLevelBadge level={result.risk_level} />
        </div>
        <div className="mt-4">
          <ConfidenceMeter value={result.confidence} label="Overall fused score" />
        </div>
      </div>

      <ExplanationPanel explanation={result.fusion_explanation} />

      {result.handwriting && (
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-800">Handwriting Analysis</h2>
            <span className="text-xs text-slate-400">{MODEL_STATUS_LABELS[result.handwriting.model_status]}</span>
          </div>
          <RiskLevelBadge level={result.handwriting.risk_level} />
          <p className="mt-2 text-xs text-slate-500">
            Model predicted class: <span className="font-mono">{result.handwriting.predicted_class}</span>
          </p>
          <div className="mt-3">
            <ConfidenceMeter value={result.handwriting.confidence} />
          </div>
          <div className="mt-4">
            <IndicatorList indicators={result.handwriting.indicators} title="Indicators" />
          </div>
        </section>
      )}

      {result.text && (
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-800">Text Analysis</h2>
            <span className="text-xs text-slate-400">{MODEL_STATUS_LABELS[result.text.model_status]}</span>
          </div>
          <RiskLevelBadge level={result.text.risk_level} />
          <div className="mt-3">
            <ConfidenceMeter value={result.text.confidence} />
          </div>
          <div className="mt-4">
            <IndicatorList indicators={result.text.indicators} title="Indicators" />
          </div>
        </section>
      )}

      <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
        {result.disclaimer.text}
      </div>

      <Button variant="secondary" className="self-start" onClick={handleStartOver}>
        Start a new assessment
      </Button>
    </div>
  );
}
