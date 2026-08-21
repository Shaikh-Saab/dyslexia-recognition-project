import { Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";
import type { ReactNode } from "react";
import { DisclaimerBanner } from "./components/layout/DisclaimerBanner";
import { Footer } from "./components/layout/Footer";
import { Header } from "./components/layout/Header";
import { AssessmentProvider, useAssessmentContext } from "./context/AssessmentContext";
import { AnalysisPage } from "./pages/AnalysisPage";
import { DisclaimerPage } from "./pages/DisclaimerPage";
import { ExperimentalLlmAssessmentPage } from "./pages/ExperimentalLlmAssessmentPage";
import { InputPage } from "./pages/InputPage";
import { LandingPage } from "./pages/LandingPage";
import { ResultsPage } from "./pages/ResultsPage";

// Phase 7 (experimental): off by default, does not affect the main flow.
const LLM_VISION_ENABLED = import.meta.env.VITE_ENABLE_LLM_VISION === "true";

function RequireConsent({ children }: { children: ReactNode }) {
  const { consentAcknowledged } = useAssessmentContext();
  if (!consentAcknowledged) {
    return <Navigate to="/disclaimer" replace />;
  }
  return <>{children}</>;
}

function AppShell() {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <DisclaimerBanner />
      <Header />
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/disclaimer" element={<DisclaimerPage />} />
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
