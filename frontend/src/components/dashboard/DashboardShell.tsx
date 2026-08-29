import { lazy, Suspense } from "react";
import { Outlet } from "react-router-dom";
import { useMotionPreference } from "../../context/MotionPreferenceContext";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";

// Lazy, matching every other HeroBackdrop call site (LandingPage,
// InputPage, AnalysisPage, ResultsPage, ExperimentalLlmAssessmentPage) --
// a static import here would pull its canvas/animation code into the main
// bundle for every route, undoing the code-splitting those already rely on
// (Vite flags this: INEFFECTIVE_DYNAMIC_IMPORT).
const HeroBackdrop = lazy(() => import("../ui/hero/HeroBackdrop"));

export function DashboardShell() {
  const { motionEnabled } = useMotionPreference();

  return (
    <div className="relative flex min-h-screen w-full bg-base">
      {/* card-surface (index.css) is a translucent, blurred panel "so the
          ambient backdrop reads through" -- this was the missing half of
          that design, never wired up when the dashboard shell was first
          built. intensity="reduced" is HeroBackdrop's dimmer/sparser visual
          preset (Phase 7's tuning table, meant for a page with real content
          on top of it) -- unrelated to the motionEnabled toggle below
          despite the name overlap; whether it animates at all is decided
          inside HeroBackdrop itself, from prefersReducedMotion (OS) OR
          !motionEnabled (this Settings toggle). */}
      <Suspense fallback={null}>
        <HeroBackdrop intensity="reduced" motionEnabled={motionEnabled} className="fixed inset-0 z-0 h-full w-full" />
      </Suspense>
      <div className="relative z-10 flex min-w-0 flex-1">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar />
          <main className="mx-auto w-full max-w-[1200px] flex-1 px-[26px] pb-[72px] pt-[30px]">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  );
}
