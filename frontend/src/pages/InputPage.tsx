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

// Not enforced anywhere in the schema (screenings.reference is bare text,
// no check constraint) -- this cap exists only so the Screenings table
// stays readable, not to police a specific format. Every school's own
// coding scheme is different; this deliberately doesn't validate the
// shape, only that something was entered.
const MAX_REFERENCE_LENGTH = 64;

export function InputPage() {
  const navigate = useNavigate();
  const { imageFile, setImageFile, textSample, setTextSample, reference, setReference } = useAssessmentContext();
  const prefersReducedMotion = usePrefersReducedMotion();

  const canSubmit = (imageFile !== null || textSample.trim().length > 0) && reference.trim().length > 0;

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
        className="pointer-events-none fixed inset-0 z-0 bg-gradient-to-b from-base/10 via-base/35 to-base/60"
      />

      <div className="relative z-10 mx-auto flex w-full max-w-2xl flex-1 flex-col px-6 py-12">
        <motion.div {...fadeIn(0)}>
          <h1 className="text-2xl font-bold text-ink">Submit a sample</h1>
          <p className="mt-1 text-sm text-ink-2">
            Provide a handwriting image, a written text sample, or both. At least one is required.
          </p>
        </motion.div>

        <motion.div {...fadeIn(0.1)} className="mt-6">
          <h2 id="handwriting-image-heading" className="mb-2 text-sm font-semibold text-ink-2">
            Handwriting image
          </h2>
          <ImageUploader file={imageFile} onChange={setImageFile} />
        </motion.div>

        <motion.div {...fadeIn(0.2)} className="mt-6">
          <h2 id="written-text-sample-heading" className="mb-2 text-sm font-semibold text-ink-2">
            Written text sample
          </h2>
          <TextSampleInput value={textSample} onChange={setTextSample} />
        </motion.div>

        <motion.div {...fadeIn(0.3)} className="mt-6">
          <h2 id="reference-code-heading" className="mb-2 text-sm font-semibold text-ink-2">
            Reference code
          </h2>
          <input
            type="text"
            value={reference}
            onChange={(e) => setReference(e.target.value.slice(0, MAX_REFERENCE_LENGTH))}
            placeholder="e.g. Y4 / 11"
            aria-labelledby="reference-code-heading"
            className="w-full rounded-lg border border-line bg-surface p-3 text-sm text-ink focus:border-sig focus:outline-none focus:ring-2 focus:ring-sig/30"
          />
          <p className="mt-1 text-xs text-ink-3">
            Use your school's own code for this pupil. Do not enter their name. This system never stores pupil
            names.
          </p>
        </motion.div>

        <motion.div {...fadeIn(0.4)}>
          <Button className="mt-8 self-start" disabled={!canSubmit} onClick={() => navigate("/analysis")}>
            Run Assessment
          </Button>
          {!canSubmit && (
            <p className="mt-2 text-xs text-ink-3">
              Add a handwriting image or a written text sample, and a reference code, to continue.
            </p>
          )}
        </motion.div>
      </div>
    </div>
  );
}
