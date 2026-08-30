import { Route, BrowserRouter as Router, Routes } from "react-router-dom";
import type { ReactNode } from "react";
import { ConsentSection } from "./components/assessment/ConsentSection";
import { DashboardShell } from "./components/dashboard/DashboardShell";
import { DisclaimerBanner } from "./components/layout/DisclaimerBanner";
import { Footer } from "./components/layout/Footer";
import { Header } from "./components/layout/Header";
import { RequireActiveAccount, RequireAuth, RequireRole, RedirectIfAuthenticated } from "./components/auth/RequireAuth";
import { AssessmentProvider, useAssessmentContext } from "./context/AssessmentContext";
import { AuthProvider } from "./context/AuthContext";
import { MotionPreferenceProvider } from "./context/MotionPreferenceContext";
import { AnalysisPage } from "./pages/AnalysisPage";
import { OverviewPage } from "./pages/dashboard/OverviewPage";
import { ScreeningsPage } from "./pages/dashboard/ScreeningsPage";
import { SettingsPage } from "./pages/dashboard/SettingsPage";
import { StaffPage } from "./pages/dashboard/StaffPage";
import { ExperimentalLlmAssessmentPage } from "./pages/ExperimentalLlmAssessmentPage";
import { InputPage } from "./pages/InputPage";
import { LandingPage } from "./pages/LandingPage";
import { ResultsPage } from "./pages/ResultsPage";
import { SignInPage } from "./pages/SignInPage";
import { UpdatePasswordPage } from "./pages/UpdatePasswordPage";

// Phase 7 (experimental): off by default, does not affect the main flow.
const LLM_VISION_ENABLED = import.meta.env.VITE_ENABLE_LLM_VISION === "true";

// Renders the consent gate inline rather than redirecting to "/" -- a
// signed-in dashboard visitor clicking "Run a screening" has no reason to
// be bounced to the public marketing page to find a checkbox. ConsentSection
// is the same component and copy LandingPage renders; setConsentAcknowledged
// is the same setter LandingPage calls, so the lifecycle is unchanged --
// reset() (called by ResultsPage's "start over") still clears it, since
// that's a property of AssessmentContext's state, not of which component
// happened to flip it to true. See docs/progress.md for why this stays a
// fresh, per-screening acknowledgment rather than a stored/expiring record.
function RequireConsent({ children }: { children: ReactNode }) {
  const { consentAcknowledged, setConsentAcknowledged } = useAssessmentContext();
  if (!consentAcknowledged) {
    return (
      <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center px-6 py-16">
        <ConsentSection ctaLabel="Continue" onSubmit={() => setConsentAcknowledged(true)} />
      </div>
    );
  }
  return <>{children}</>;
}

function AppShell() {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded-lg focus:bg-accent focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-accent-foreground"
      >
        Skip to content
      </a>
      <DisclaimerBanner />
      <Header />
      <main id="main-content" tabIndex={-1} className="relative z-10 flex flex-1 flex-col outline-none">
        <Routes>
          <Route path="/" element={<LandingPage />} />
          {/* RequireActiveAccount, not RequireAuth -- these three routes can
              submit a real assessment to a third-party AI service, which
              needs an approved account, not just a session. See
              RequireActiveAccount's own comment in RequireAuth.tsx for why
              this used to be dashboard-only and that was a live
              authorization gap. Replaces RequireAuth entirely rather than
              nesting both, matching how /dashboard already does this --
              RequireActiveAccount does its own !user check internally. */}
          <Route
            path="/input"
            element={
              <RequireActiveAccount>
                <RequireConsent>
                  <InputPage />
                </RequireConsent>
              </RequireActiveAccount>
            }
          />
          <Route
            path="/analysis"
            element={
              <RequireActiveAccount>
                <RequireConsent>
                  <AnalysisPage />
                </RequireConsent>
              </RequireActiveAccount>
            }
          />
          <Route
            path="/results"
            element={
              <RequireActiveAccount>
                <RequireConsent>
                  <ResultsPage />
                </RequireConsent>
              </RequireActiveAccount>
            }
          />
          {LLM_VISION_ENABLED && (
            <Route
              path="/experimental/llm-assessment"
              element={
                <RequireAuth>
                  <ExperimentalLlmAssessmentPage />
                </RequireAuth>
              }
            />
          )}
        </Routes>
      </main>
      <Footer />
    </div>
  );
}

function App() {
  return (
    <Router>
      <MotionPreferenceProvider>
        <AuthProvider>
          <AssessmentProvider>
            {/* /sign-in is a sibling of AppShell, not nested inside it -- the
                auth screen spec calls for a full-viewport layout with no app
                chrome (no DisclaimerBanner/Header/Footer). Everything else
                keeps the existing chromed layout via AppShell's own nested
                Routes. */}
            <Routes>
              <Route
                path="/sign-in"
                element={
                  <RedirectIfAuthenticated>
                    <SignInPage />
                  </RedirectIfAuthenticated>
                }
              />
              {/* Landing page for the resetPasswordForEmail() link -- needs
                  *a* session (RequireAuth), not an active/approved one, since
                  password reset must work regardless of account status. */}
              <Route
                path="/reset-password"
                element={
                  <RequireAuth>
                    <UpdatePasswordPage />
                  </RequireAuth>
                }
              />
              {/* The dashboard has its own persistent chrome (Sidebar/TopBar,
                  see DashboardShell) -- a sibling of AppShell, not nested in
                  it, so the public site's Header/Footer/DisclaimerBanner
                  never render alongside it. RequireActiveAccount on the
                  parent covers session + active-status for every child
                  route; /dashboard/staff additionally needs RequireRole,
                  since RequireActiveAccount only guarantees an active
                  account, not a specific one. */}
              <Route
                path="/dashboard"
                element={
                  <RequireActiveAccount>
                    <DashboardShell />
                  </RequireActiveAccount>
                }
              >
                <Route index element={<OverviewPage />} />
                <Route path="screenings" element={<ScreeningsPage />} />
                <Route
                  path="staff"
                  element={
                    <RequireRole role="Administrator">
                      <StaffPage />
                    </RequireRole>
                  }
                />
                <Route path="settings" element={<SettingsPage />} />
              </Route>
              <Route path="/*" element={<AppShell />} />
            </Routes>
          </AssessmentProvider>
        </AuthProvider>
      </MotionPreferenceProvider>
    </Router>
  );
}

export default App;
