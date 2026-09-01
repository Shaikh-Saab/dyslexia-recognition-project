import { lazy, Suspense } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { ChevronDown } from "lucide-react";
import { ConsentSection } from "../components/assessment/ConsentSection";
import { useAssessmentContext } from "../context/AssessmentContext";
import { useMotionPreference } from "../context/MotionPreferenceContext";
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
  const { motionEnabled } = useMotionPreference();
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
        <HeroBackdrop intensity="full" motionEnabled={motionEnabled} className="fixed inset-0 z-0 h-full w-full" />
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
            // 2026-08-31: was a bare w-[640px] -- fine on desktop, but wider
            // than any viewport wider than that (or, this being centered
            // via -translate-x-1/2, "off either edge") and this container's
            // own overflow was never clipping it -- at 390px it pushed
            // document.documentElement.scrollWidth to 515px, giving the
            // whole page real horizontal scroll for a purely decorative,
            // pointer-events-none glow. max-w-[100vw] caps it at the
            // viewport width without touching the 640px it already has
            // room for on anything wider; the translate-centering math is
            // unaffected since transform percentages resolve against the
            // element's own (now-capped) box.
            className="pointer-events-none absolute left-1/2 top-1/2 -z-10 h-[380px] w-[640px] max-w-[100vw] -translate-x-1/2 -translate-y-1/2 rounded-full bg-radial from-base/65 via-base/20 to-transparent blur-2xl"
          />
          <h1 className="text-4xl font-bold leading-tight text-ink sm:text-5xl">
            Early Risk Assessment System
          </h1>
          <p className="mt-2 text-xl text-ink-2 sm:text-2xl">for Learning Disabilities</p>

          <motion.div
            animate={prefersReducedMotion ? { y: 0 } : { y: [0, 6, 0] }}
            transition={{ duration: 1.6, repeat: prefersReducedMotion ? 0 : Infinity, ease: "easeInOut" }}
            whileInView={{ opacity: 1 }}
            className="mt-12 flex flex-col items-center gap-1 text-ink-3"
            aria-hidden="true"
          >
            <span className="text-xs uppercase tracking-wider">Scroll</span>
            <ChevronDown className="size-6" />
          </motion.div>
        </motion.section>

        {/* Section 2: explainer */}
        <motion.section {...revealProps()} className="mx-auto flex w-full max-w-3xl flex-col px-6 py-20">
          <div className="rounded-3xl border border-line bg-base/70 p-6 backdrop-blur-sm sm:p-10">
            <p className="mx-auto max-w-2xl text-center text-ink-2">
              An AI-assisted preliminary screening tool that analyzes handwriting and writing samples for potential
              indicators associated with dyslexia and ADHD — helping teachers and parents identify students who may
              benefit from further professional evaluation, earlier.
            </p>

            <div className="mt-16 text-center">
              <h2 className="text-2xl font-bold text-ink">What this tool does</h2>
              <p className="mt-2 text-ink-2">
                A quick look at what it is, who it's for, and where its limits are.
              </p>
            </div>

            <div className="mt-10">
              <Suspense fallback={null}>
                <CircularCarousel items={HOME_SHOWCASE_ITEMS} />
              </Suspense>
            </div>

            <p className="mx-auto mt-16 max-w-md text-center text-sm text-ink-3">
              Aligned with UN Sustainable Development Goal 4: Quality Education.
            </p>
          </div>
        </motion.section>

        {/* Section 3: consent -- ConsentSection is the single source of
            this copy, shared with RequireConsent's inline gate at /input.
            Do not fork this text back apart. */}
        <motion.section {...revealProps(0.1)} className="mx-auto flex w-full max-w-2xl flex-col px-6 py-20">
          <ConsentSection ctaLabel="Start Assessment" onSubmit={handleStart} />
        </motion.section>
      </div>
    </div>
  );
}
