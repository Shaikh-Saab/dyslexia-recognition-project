import { lazy, Suspense, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { ChevronDown } from "lucide-react";
import { Button } from "../components/common/Button";
import { useAssessmentContext } from "../context/AssessmentContext";
import { usePrefersReducedMotion } from "../hooks/usePrefersReducedMotion";
import { HOME_SHOWCASE_ITEMS } from "../data/homeShowcaseItems";

const HeroBackdrop = lazy(() => import("../components/ui/hero/HeroBackdrop"));
const CircularCarousel = lazy(() =>
  import("../components/ui/carousel/circular-carousel").then((m) => ({ default: m.CircularCarousel })),
);

const EASE = [0.22, 1, 0.36, 1] as const;

export function LandingPage() {
  const navigate = useNavigate();
  const { setConsentAcknowledged } = useAssessmentContext();
  const [checked, setChecked] = useState(false);
  const prefersReducedMotion = usePrefersReducedMotion();

  const handleStart = () => {
    setConsentAcknowledged(true);
    navigate("/input");
  };

  const revealProps = (delay = 0) =>
    prefersReducedMotion
      ? { initial: { opacity: 1, y: 0 }, whileInView: { opacity: 1, y: 0 }, viewport: { once: true } }
      : {
          initial: { opacity: 0, y: 24 },
          whileInView: { opacity: 1, y: 0 },
          viewport: { once: true, amount: 0.4 },
          transition: { duration: 0.6, delay, ease: EASE },
        };

  return (
    <div className="relative flex-1">
      <Suspense fallback={null}>
        <HeroBackdrop intensity="full" className="fixed inset-0 z-0 h-full w-full" />
      </Suspense>

      <div className="relative z-10 flex flex-col">
        {/* Section 1: hero */}
        <motion.section
          initial={prefersReducedMotion ? { opacity: 1, y: 0 } : { opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, ease: EASE }}
          className="relative mx-auto flex min-h-[88svh] w-full max-w-2xl flex-col items-center justify-center px-6 py-16 text-center"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute left-1/2 top-1/2 -z-10 h-[380px] w-[640px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-radial from-background/65 via-background/20 to-transparent blur-2xl"
          />
          <h1 className="text-4xl font-bold leading-tight text-text-primary sm:text-5xl">
            Early Risk Assessment System
          </h1>
          <p className="mt-2 text-xl text-text-secondary sm:text-2xl">for Learning Disabilities</p>

          <motion.div
            animate={prefersReducedMotion ? { y: 0 } : { y: [0, 6, 0] }}
            transition={{ duration: 1.6, repeat: prefersReducedMotion ? 0 : Infinity, ease: "easeInOut" }}
            whileInView={{ opacity: 1 }}
            className="mt-12 flex flex-col items-center gap-1 text-text-muted"
            aria-hidden="true"
          >
            <span className="text-xs uppercase tracking-wider">Scroll</span>
            <ChevronDown className="size-6" />
          </motion.div>
        </motion.section>

        {/* Section 2: explainer */}
        <motion.section {...revealProps()} className="mx-auto flex w-full max-w-3xl flex-col px-6 py-20">
          <div className="rounded-3xl border border-border bg-background/70 p-6 backdrop-blur-sm sm:p-10">
            <p className="mx-auto max-w-2xl text-center text-text-secondary">
              An AI-assisted preliminary screening tool that analyzes handwriting and writing samples for potential
              indicators associated with dyslexia and ADHD — helping teachers and parents identify students who may
              benefit from further professional evaluation, earlier.
            </p>

            <div className="mt-16 text-center">
              <h2 className="text-2xl font-bold text-text-primary">What this tool does</h2>
              <p className="mt-2 text-text-secondary">
                A quick look at what it is, who it's for, and where its limits are.
              </p>
            </div>

            <div className="mt-10">
              <Suspense fallback={null}>
                <CircularCarousel items={HOME_SHOWCASE_ITEMS} />
              </Suspense>
            </div>

            <p className="mx-auto mt-16 max-w-md text-center text-sm text-text-muted">
              Aligned with UN Sustainable Development Goal 4: Quality Education.
            </p>
          </div>
        </motion.section>

        {/* Section 3: consent */}
        <motion.section {...revealProps(0.1)} className="mx-auto flex w-full max-w-2xl flex-col px-6 py-20">
          <div className="rounded-2xl border border-border bg-surface-elevated/80 p-8 backdrop-blur-md">
            <h2 className="text-2xl font-bold text-text-primary">Before you continue</h2>
            <div className="mt-4 space-y-3 rounded-lg border border-warning-border bg-warning-bg p-4 text-sm text-warning-text">
              <p>
                This tool provides an <strong>AI-generated preliminary risk screening</strong>, based on
                handwriting and/or writing-sample patterns. It is <strong>not a medical or clinical diagnosis</strong>.
              </p>
              <p>
                Results should be treated as an early indicator only. Please consult a qualified educational
                psychologist or medical professional for a formal evaluation.
              </p>
              <p>
                Uploaded samples are processed in memory to generate your result and are <strong>not stored</strong>{" "}
                by default.
              </p>
            </div>
            <label className="mt-6 flex items-start gap-2 text-sm text-text-secondary">
              <input
                type="checkbox"
                checked={checked}
                onChange={(e) => setChecked(e.target.checked)}
                className="mt-1 h-5 w-5 rounded border-border bg-surface text-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              />
              I understand this is not a diagnosis, and I consent to submitting a sample for AI-based screening.
            </label>
            <Button className="mt-6 self-start" disabled={!checked} onClick={handleStart}>
              Start Assessment
            </Button>
            {!checked && (
              <p className="mt-2 text-xs text-text-muted">
                Check the box above to enable the Start Assessment button.
              </p>
            )}
          </div>
        </motion.section>
      </div>
    </div>
  );
}
