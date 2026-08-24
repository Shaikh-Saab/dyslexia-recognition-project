import { lazy, Suspense } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { Button } from "../components/common/Button";
import { ImageUploader } from "../components/input/ImageUploader";
import { TextSampleInput } from "../components/input/TextSampleInput";
import { useAssessmentContext } from "../context/AssessmentContext";
import { usePrefersReducedMotion } from "../hooks/usePrefersReducedMotion";

const HeroBackdrop = lazy(() => import("../components/ui/hero/HeroBackdrop"));

const EASE = [0.22, 1, 0.36, 1] as const;

export function InputPage() {
  const navigate = useNavigate();
  const { imageFile, setImageFile, textSample, setTextSample } = useAssessmentContext();
  const prefersReducedMotion = usePrefersReducedMotion();

  const canSubmit = imageFile !== null || textSample.trim().length > 0;

  function fadeIn(delay: number) {
    return prefersReducedMotion
      ? { initial: { opacity: 1, y: 0 }, animate: { opacity: 1, y: 0 } }
      : {
          initial: { opacity: 0, y: 16 },
          animate: { opacity: 1, y: 0 },
          transition: { duration: 0.5, delay, ease: EASE },
        };
  }

  return (
    <div className="relative flex flex-1 flex-col">
      <Suspense fallback={null}>
        <HeroBackdrop intensity="reduced" className="fixed inset-0 z-0 h-full w-full" />
      </Suspense>
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 bg-gradient-to-b from-background/10 via-background/35 to-background/60"
      />

      <div className="relative z-10 mx-auto flex w-full max-w-2xl flex-1 flex-col px-6 py-12">
        <motion.div {...fadeIn(0)}>
          <h1 className="text-2xl font-bold text-text-primary">Submit a sample</h1>
          <p className="mt-1 text-sm text-text-secondary">
            Provide a handwriting image, a written text sample, or both. At least one is required.
          </p>
        </motion.div>

        <motion.div {...fadeIn(0.1)} className="mt-6">
          <h2 id="handwriting-image-heading" className="mb-2 text-sm font-semibold text-text-secondary">
            Handwriting image
          </h2>
          <ImageUploader file={imageFile} onChange={setImageFile} />
        </motion.div>

        <motion.div {...fadeIn(0.2)} className="mt-6">
          <h2 id="written-text-sample-heading" className="mb-2 text-sm font-semibold text-text-secondary">
            Written text sample
          </h2>
          <TextSampleInput value={textSample} onChange={setTextSample} />
        </motion.div>

        <motion.div {...fadeIn(0.3)}>
          <Button className="mt-8 self-start" disabled={!canSubmit} onClick={() => navigate("/analysis")}>
            Run Assessment
          </Button>
          {!canSubmit && (
            <p className="mt-2 text-xs text-text-muted">
              Add a handwriting image or a written text sample to continue.
            </p>
          )}
        </motion.div>
      </div>
    </div>
  );
}
