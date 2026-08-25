import { Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";
import type { ReactNode } from "react";
import { DisclaimerBanner } from "./components/layout/DisclaimerBanner";
import { Footer } from "./components/layout/Footer";
import { Header } from "./components/layout/Header";
import { RequireAuth, RedirectIfAuthenticated } from "./components/auth/RequireAuth";
import { AssessmentProvider, useAssessmentContext } from "./context/AssessmentContext";
import { AuthProvider } from "./context/AuthContext";
import { AnalysisPage } from "./pages/AnalysisPage";
import { ExperimentalLlmAssessmentPage } from "./pages/ExperimentalLlmAssessmentPage";
import { InputPage } from "./pages/InputPage";
import { LandingPage } from "./pages/LandingPage";
import { ResultsPage } from "./pages/ResultsPage";
import { SignInPage } from "./pages/SignInPage";
import { UpdatePasswordPage } from "./pages/UpdatePasswordPage";

// Phase 7 (experimental): off by default, does not affect the main flow.
const LLM_VISION_ENABLED = import.meta.env.VITE_ENABLE_LLM_VISION === "true";

function RequireConsent({ children }: { children: ReactNode }) {
  const { consentAcknowledged } = useAssessmentContext();
  if (!consentAcknowledged) {
    return <Navigate to="/" replace />;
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
          <Route
            path="/input"
            element={
              <RequireAuth>
                <RequireConsent>
                  <InputPage />
                </RequireConsent>
              </RequireAuth>
            }
          />
          <Route
            path="/analysis"
            element={
              <RequireAuth>
                <RequireConsent>
                  <AnalysisPage />
                </RequireConsent>
              </RequireAuth>
            }
          />
          <Route
            path="/results"
            element={
              <RequireAuth>
                <RequireConsent>
                  <ResultsPage />
                </RequireConsent>
              </RequireAuth>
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
            <Route path="/*" element={<AppShell />} />
          </Routes>
        </AssessmentProvider>
      </AuthProvider>
    </Router>
  );
}

export default App;
