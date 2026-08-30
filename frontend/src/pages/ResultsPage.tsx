import { lazy, Suspense, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "../components/common/Button";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { ExplanationPanel } from "../components/results/ExplanationPanel";
import { IndicatorList } from "../components/results/IndicatorList";
import { RiskLevelBadge } from "../components/results/RiskLevelBadge";
import { VisionResultPanel } from "../components/results/VisionResultPanel";
import { useAssessmentContext } from "../context/AssessmentContext";
import type { AssessmentResult, LLMVisionAssessment } from "../types/assessment";

const HeroBackdrop = lazy(() => import("../components/ui/hero/HeroBackdrop"));

const MODEL_STATUS_LABELS: Record<string, string> = {
  untrained_backbone: "Untrained model (architecture demo only — not yet trained on real data)",
  pretrained_heuristic: "Pretrained embeddings + heuristic rules (not fine-tuned)",
  fine_tuned: "Fine-tuned on labeled data",
};

// The CNN/text pathway's confidence is a genuine 0-1 float, unlike the
// Gemini pathway's low/moderate/high category (see ConfidenceMeter.tsx) --
// deliberately shown here as plain, explicitly-labelled percentage text
// rather than routed through ConfidenceMeter or bucketed into a category
// that doesn't exist for this pathway. This is a difference in what kind
// of value each pathway returns, not an inconsistency to unify later.
function ModelConfidence({ value }: { value: number }) {
  return (
    <p className="text-xs text-text-muted">
      Model confidence: <span className="font-medium text-text-secondary">{Math.round(value * 100)}%</span>
    </p>
  );
}

// Only LLMVisionAssessment (the /assess/vision response, used for image-only
// submissions) carries a `provider` field -- CombinedAssessmentResponse never
// does. Cheap, reliable runtime discriminant between the two result shapes.
function isVisionResult(result: AssessmentResult): result is LLMVisionAssessment {
  return "provider" in result;
}

function ResultsBackdrop() {
  return (
    <>
      <Suspense fallback={null}>
        <HeroBackdrop intensity="reduced" className="fixed inset-0 z-0 h-full w-full" />
      </Suspense>
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 bg-gradient-to-b from-background/10 via-background/35 to-background/60"
      />
    </>
  );
}

export function ResultsPage() {
  const navigate = useNavigate();
  const { result, reference, reset, saveStatus, attemptSave } = useAssessmentContext();
  // Local, not context state: dismissing this banner is a per-view
  // presentation choice, not something that needs to survive a page
  // transition. reset() ("Start a new assessment") already clears
  // saveStatus back to "idle" for the next attempt regardless.
  const [saveBannerDismissed, setSaveBannerDismissed] = useState(false);

  if (!result) {
    return (
      <div className="relative flex flex-1 flex-col">
        <ResultsBackdrop />
        <div className="relative z-10 mx-auto flex max-w-2xl flex-1 flex-col items-center justify-center px-6 py-16 text-center">
          <p className="text-text-secondary">No result to show yet.</p>
          <Button className="mt-4" onClick={() => navigate("/input")}>
            Start an assessment
          </Button>
        </div>
      </div>
    );
  }

  const handleStartOver = () => {
    reset();
    navigate("/");
  };

  if (isVisionResult(result)) {
    return (
      <div className="relative flex flex-1 flex-col">
        <ResultsBackdrop />
        <div
          className="relative z-10 mx-auto flex w-full max-w-2xl flex-1 flex-col gap-6 px-6 py-12"
          aria-live="polite"
          aria-atomic="true"
        >
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Assessment Result</h1>
          </div>

          {/* Non-blocking: the result above renders regardless of whether
              this saved. Losing the record is acceptable; losing the
              result the user waited for is not. Dismissible because,
              unlike every other ErrorBanner use, this doesn't block
              anything the user still needs to do. */}
          {saveStatus === "failed" && !saveBannerDismissed && (
            <ErrorBanner
              message="This result wasn't saved to your school's records."
              onRetry={() => {
                // `result` here is ResultsPage's own fresh read of context
                // at this render, not a stale closure -- this component
                // only ever renders once `result` is non-null.
                void attemptSave(result, reference);
              }}
              onDismiss={() => setSaveBannerDismissed(true)}
            />
          )}

          <VisionResultPanel result={result} />

          <Button variant="secondary" className="self-start" onClick={handleStartOver}>
            Start a new assessment
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="relative flex flex-1 flex-col">
      <ResultsBackdrop />
      <div
        className="relative z-10 mx-auto flex w-full max-w-2xl flex-1 flex-col gap-6 px-6 py-12"
        aria-live="polite"
        aria-atomic="true"
      >
        <div>
          <h1 className="text-2xl font-bold text-text-primary">Assessment Result</h1>
          <div className="mt-3 flex items-center gap-3">
            <RiskLevelBadge level={result.risk_level} />
          </div>
          <div className="mt-4">
            <ModelConfidence value={result.confidence} />
          </div>
        </div>

        <ExplanationPanel explanation={result.fusion_explanation} />

        {result.handwriting && (
          <section className="rounded-lg border border-border bg-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-text-primary">Handwriting Analysis</h2>
              <span className="text-xs text-text-muted">{MODEL_STATUS_LABELS[result.handwriting.model_status]}</span>
            </div>
            <RiskLevelBadge level={result.handwriting.risk_level} />
            <p className="mt-2 text-xs text-text-muted">
              Model predicted class: <span className="font-mono">{result.handwriting.predicted_class}</span>
            </p>
            <div className="mt-3">
              <ModelConfidence value={result.handwriting.confidence} />
            </div>
            <div className="mt-4">
              <IndicatorList indicators={result.handwriting.indicators} title="Indicators" />
            </div>
          </section>
        )}

        {result.text && (
          <section className="rounded-lg border border-border bg-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-text-primary">Text Analysis</h2>
              <span className="text-xs text-text-muted">{MODEL_STATUS_LABELS[result.text.model_status]}</span>
            </div>
            <RiskLevelBadge level={result.text.risk_level} />
            <div className="mt-3">
              <ModelConfidence value={result.text.confidence} />
            </div>
            <div className="mt-4">
              <IndicatorList indicators={result.text.indicators} title="Indicators" />
            </div>
          </section>
        )}

        <div className="rounded-lg border border-line bg-raised p-4 text-sm text-ink-2">
          {result.disclaimer.text}
        </div>

        <Button variant="secondary" className="self-start" onClick={handleStartOver}>
          Start a new assessment
        </Button>
      </div>
    </div>
  );
}
