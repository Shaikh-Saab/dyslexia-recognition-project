import { Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";
import type { ReactNode } from "react";
import { DisclaimerBanner } from "./components/layout/DisclaimerBanner";
import { Footer } from "./components/layout/Footer";
import { Header } from "./components/layout/Header";
import { AssessmentProvider, useAssessmentContext } from "./context/AssessmentContext";
import { AnalysisPage } from "./pages/AnalysisPage";
import { ExperimentalLlmAssessmentPage } from "./pages/ExperimentalLlmAssessmentPage";
import { InputPage } from "./pages/InputPage";
import { LandingPage } from "./pages/LandingPage";
import { ResultsPage } from "./pages/ResultsPage";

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
              <RequireConsent>
                <InputPage />
              </RequireConsent>
            }
          />
          <Route
            path="/analysis"
            element={
              <RequireConsent>
                <AnalysisPage />
              </RequireConsent>
            }
          />
          <Route
            path="/results"
            element={
              <RequireConsent>
                <ResultsPage />
              </RequireConsent>
            }
          />
          {LLM_VISION_ENABLED && (
            <Route path="/experimental/llm-assessment" element={<ExperimentalLlmAssessmentPage />} />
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
      <AssessmentProvider>
        <AppShell />
      </AssessmentProvider>
    </Router>
  );
}

export default App;
