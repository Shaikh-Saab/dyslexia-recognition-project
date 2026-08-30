import { useCallback } from "react";
import { postCombined, postVision, waitForBackendReady } from "../api/client";
import { useAssessmentContext } from "../context/AssessmentContext";
import type { AssessmentResult } from "../types/assessment";

export function useAssessment() {
  const { imageFile, textSample, reference, setLoading, setLoadingMessage, setError, setResult, attemptSave } =
    useAssessmentContext();

  const runAssessment = useCallback(async () => {
    setLoading(true);
    setError(null);
    // Declared outside the try block so it's still in scope afterward --
    // attemptSave() needs the exact value just received here, not
    // whatever's sitting in context state (see AssessmentContext.tsx's
    // 2026-08-31 bugfix note for why that distinction matters).
    let result: AssessmentResult;
    try {
      // On first launch the backend may still be loading its models; wait
      // for it to report ready instead of racing it and surfacing a raw
      // "Failed to fetch" for what's really just a startup delay.
      setLoadingMessage("Starting up the analysis server — this can take a couple of minutes on first launch...");
      await waitForBackendReady();

      setLoadingMessage("Analyzing your sample...");
      const text = textSample.trim() ? textSample.trim() : null;
      // Image-only submissions go through the vision pathway (Gemini by
      // default) -- the CNN-driven /assess/combined fusion path is reserved
      // for when a text sample is also provided, unchanged from before.
      result = imageFile && !text ? await postVision(imageFile) : await postCombined(imageFile, text);
      setResult(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong while running the assessment.");
      // Return here, not just let the function fall through -- there is no
      // result to save, and attemptSave() below must never run off the back
      // of a failed assessment. `finally` still runs before this returns.
      return;
    } finally {
      setLoading(false);
      setLoadingMessage(null);
    }

    // Deliberately outside the try/catch above: attemptSave() has its own
    // internal try/catch (AssessmentContext.tsx) specifically so a save
    // failure can never be mistaken for an assessment failure by the catch
    // block above, or delay/block the result the user already has -- by
    // this point setResult() has already run and the result is already
    // visible to whatever's watching it (AnalysisPage's navigate-on-result
    // effect fires well before this resolves). Passing the local `result`
    // and the current `reference` directly, not reading them back out of
    // context -- see AssessmentContext.tsx's attemptSave() for why.
    await attemptSave(result, reference);
  }, [imageFile, textSample, reference, setLoading, setLoadingMessage, setError, setResult, attemptSave]);

  return { runAssessment };
}
