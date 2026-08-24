import { lazy, Suspense, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { Spinner } from "../components/common/Spinner";
import { useAssessmentContext } from "../context/AssessmentContext";
import { useAssessment } from "../hooks/useAssessment";

const HeroBackdrop = lazy(() => import("../components/ui/hero/HeroBackdrop"));

export function AnalysisPage() {
  const navigate = useNavigate();
  const { loading, loadingMessage, error, result } = useAssessmentContext();
  const { runAssessment } = useAssessment();
  const hasStarted = useRef(false);

  useEffect(() => {
    if (!hasStarted.current) {
      hasStarted.current = true;
      runAssessment();
    }
  }, [runAssessment]);

  useEffect(() => {
    if (result) {
      navigate("/results");
    }
  }, [result, navigate]);

  return (
    <div className="relative flex flex-1 flex-col">
      <Suspense fallback={null}>
        <HeroBackdrop intensity="reduced" className="fixed inset-0 z-0 h-full w-full" />
      </Suspense>
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 bg-gradient-to-b from-background/10 via-background/35 to-background/60"
      />

      <div
        className="relative z-10 mx-auto flex w-full max-w-2xl flex-1 flex-col items-center justify-center px-6 py-16 text-center"
        aria-live="polite"
        aria-atomic="true"
      >
        {loading && (
          <>
            <Spinner />
            <p className="mt-4 text-text-secondary">{loadingMessage ?? "Analyzing your sample..."}</p>
            <p className="mt-1 text-xs text-text-muted">
              Running handwriting and/or text analysis. This may take a few seconds.
            </p>
          </>
        )}
        {error && (
          <div className="w-full">
            <ErrorBanner message={error} onRetry={runAssessment} />
          </div>
        )}
      </div>
    </div>
  );
}
