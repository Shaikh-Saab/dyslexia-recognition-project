import { useCallback } from "react";
import { postCombined, postVision, waitForBackendReady } from "../api/client";
import { useAssessmentContext } from "../context/AssessmentContext";

export function useAssessment() {
  const { imageFile, textSample, setLoading, setLoadingMessage, setError, setResult } = useAssessmentContext();

  const runAssessment = useCallback(async () => {
    setLoading(true);
    setError(null);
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
      const result = imageFile && !text ? await postVision(imageFile) : await postCombined(imageFile, text);
      setResult(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong while running the assessment.");
    } finally {
      setLoading(false);
      setLoadingMessage(null);
    }
  }, [imageFile, textSample, setLoading, setLoadingMessage, setError, setResult]);

  return { runAssessment };
}
