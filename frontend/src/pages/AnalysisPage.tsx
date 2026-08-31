import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { Spinner } from "../components/common/Spinner";
import { useAssessmentContext } from "../context/AssessmentContext";
import { useAssessment } from "../hooks/useAssessment";

const HeroBackdrop = lazy(() => import("../components/ui/hero/HeroBackdrop"));

// How often the screen-reader announcement updates while still waiting --
// deliberately much coarser than the visible counter, which ticks every
// second. A live region announcing a number every second is unusable.
const ANNOUNCE_INTERVAL_S = 20;

function formatElapsed(totalSeconds: number): string {
  if (totalSeconds < 60) return `${totalSeconds}s`;
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}m ${String(seconds).padStart(2, "0")}s`;
}

export function AnalysisPage() {
  const navigate = useNavigate();
  const { loading, loadingMessage, error, result } = useAssessmentContext();
  const { runAssessment } = useAssessment();
  const hasStarted = useRef(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [announcement, setAnnouncement] = useState("");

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

  // Real elapsed time -- not a fabricated progress percentage, just how
  // long this has actually taken so far. Resets whenever a fresh attempt
  // starts (loading flips false -> true, whether that's the first attempt
  // or a retry).
  useEffect(() => {
    if (!loading) {
      setElapsedSeconds(0);
      return;
    }
    const interval = setInterval(() => setElapsedSeconds((s) => s + 1), 1000);
    return () => clearInterval(interval);
  }, [loading]);

  // The accessible announcement, deliberately decoupled from the
  // second-by-second visible counter above. coarseElapsedBucket only
  // changes once every ANNOUNCE_INTERVAL_S ticks, so this effect -- and
  // the DOM text it writes, which is what actually triggers a screen
  // reader announcement -- fires far less often than the visible counter,
  // plus immediately on a real phase change (loadingMessage itself
  // changing, e.g. server-ready -> analyzing).
  const coarseElapsedBucket = Math.floor(elapsedSeconds / ANNOUNCE_INTERVAL_S);
  useEffect(() => {
    if (!loading) return;
    const phase = loadingMessage ?? "Analyzing your sample...";
    setAnnouncement(
      coarseElapsedBucket === 0 ? phase : `${phase} ${coarseElapsedBucket * ANNOUNCE_INTERVAL_S} seconds elapsed.`,
    );
  }, [loading, loadingMessage, coarseElapsedBucket]);

  useEffect(() => {
    if (error) setAnnouncement(error);
  }, [error]);

  return (
    <div className="relative flex flex-1 flex-col">
      <Suspense fallback={null}>
        <HeroBackdrop intensity="reduced" className="fixed inset-0 z-0 h-full w-full" />
      </Suspense>
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 bg-gradient-to-b from-background/10 via-background/35 to-background/60"
      />

      <div className="relative z-10 mx-auto flex w-full max-w-2xl flex-1 flex-col items-center justify-center px-6 py-16 text-center">
        {/* The one live region on this page. Everything visible below is
            deliberately NOT wired to aria-live (the ticking counter
            especially -- see formatElapsed) since re-announcing on every
            visual change here would be constant noise. This carries the
            same information at a sane cadence instead: immediately on a
            real phase change or an error, otherwise at most once every
            ANNOUNCE_INTERVAL_S seconds. */}
        <span className="sr-only" aria-live="polite" aria-atomic="true">
          {announcement}
        </span>

        {loading && (
          <>
            <Spinner />
            <p className="mt-4 text-text-secondary" aria-hidden="true">
              {loadingMessage ?? "Analyzing your sample..."}
            </p>
            <p className="mt-1 text-xs text-text-muted" aria-hidden="true">
              {formatElapsed(elapsedSeconds)} elapsed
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
