import { useCallback } from "react";
import { postCombined, postVision } from "../api/client";
import { useAssessmentContext } from "../context/AssessmentContext";

export function useAssessment() {
  const { imageFile, textSample, setLoading, setError, setResult } = useAssessmentContext();

  const runAssessment = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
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
    }
  }, [imageFile, textSample, setLoading, setError, setResult]);

  return { runAssessment };
}
