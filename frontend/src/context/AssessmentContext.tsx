import { createContext, useContext, useState, type ReactNode } from "react";
import { useAuth } from "./AuthContext";
import { saveScreening } from "../lib/dashboardData";
import type { AssessmentResult, LLMVisionAssessment } from "../types/assessment";

export type SaveStatus = "idle" | "saving" | "saved" | "failed";

interface AssessmentState {
  consentAcknowledged: boolean;
  imageFile: File | null;
  textSample: string;
  reference: string;
  loading: boolean;
  loadingMessage: string | null;
  error: string | null;
  result: AssessmentResult | null;
  saveStatus: SaveStatus;
}

interface AssessmentContextValue extends AssessmentState {
  setConsentAcknowledged: (value: boolean) => void;
  setImageFile: (file: File | null) => void;
  setTextSample: (text: string) => void;
  setReference: (value: string) => void;
  setLoading: (value: boolean) => void;
  setLoadingMessage: (message: string | null) => void;
  setError: (error: string | null) => void;
  setResult: (result: AssessmentResult | null) => void;
  // Attempts to persist the current result as a screening. A no-op (leaves
  // saveStatus untouched) if there's no result yet or it's not a vision
  // assessment -- see docs/progress.md for why the CNN/text pathway is
  // deliberately never saved. Exposed on the context, not just called
  // internally after a fresh assessment, so ResultsPage's "Retry" can call
  // the exact same path rather than duplicating it.
  attemptSave: () => Promise<void>;
  reset: () => void;
}

const initialState: AssessmentState = {
  consentAcknowledged: false,
  imageFile: null,
  textSample: "",
  reference: "",
  loading: false,
  loadingMessage: null,
  error: null,
  result: null,
  saveStatus: "idle",
};

const AssessmentContext = createContext<AssessmentContextValue | undefined>(undefined);

// Only LLMVisionAssessment (the /assess/vision response) carries a
// `provider` field -- CombinedAssessmentResponse never does. Same
// discriminant already used in ResultsPage.tsx/dashboardData.ts.
function isVisionAssessment(result: AssessmentResult): result is LLMVisionAssessment {
  return "provider" in result;
}

export function AssessmentProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AssessmentState>(initialState);
  // AssessmentProvider is nested inside AuthProvider in App.tsx, so the
  // signed-in user's id and school are already available here -- the save
  // needs both (school_id/created_by), and RLS (screenings_insert_own_school)
  // independently re-checks both server-side regardless of what's sent.
  const { user, profile } = useAuth();

  // Kept off useCallback deliberately: this already closes over `state`
  // fresh on every AssessmentProvider render, same as every setter below,
  // and this file has never memoized those either.
  const attemptSave = async (): Promise<void> => {
    const { result, reference } = state;
    if (!result || !isVisionAssessment(result)) return;

    if (!user || !profile) {
      // Shouldn't happen -- RequireActiveAccount guarantees both by the
      // time /analysis can run -- but failing visibly beats pretending the
      // save succeeded if it somehow does.
      setState((s) => ({ ...s, saveStatus: "failed" }));
      return;
    }

    setState((s) => ({ ...s, saveStatus: "saving" }));
    try {
      const saved = await saveScreening({
        reference: reference.trim(),
        assessment: result,
        // The vision pathway (postVision) only ever runs for an image-only
        // submission (see useAssessment.ts's branch) -- always exactly this.
        inputs: ["image"],
        schoolId: profile.schoolId,
        createdBy: user.id,
      });
      setState((s) => ({ ...s, saveStatus: saved ? "saved" : "failed" }));
    } catch {
      // Never let a save failure look like an assessment failure -- this
      // is entirely separate from the try/catch around postVision/
      // postCombined in useAssessment.ts, which must never see this.
      setState((s) => ({ ...s, saveStatus: "failed" }));
    }
  };

  const value: AssessmentContextValue = {
    ...state,
    setConsentAcknowledged: (value) => setState((s) => ({ ...s, consentAcknowledged: value })),
    setImageFile: (file) => setState((s) => ({ ...s, imageFile: file })),
    setTextSample: (text) => setState((s) => ({ ...s, textSample: text })),
    setReference: (value) => setState((s) => ({ ...s, reference: value })),
    setLoading: (value) => setState((s) => ({ ...s, loading: value })),
    setLoadingMessage: (message) => setState((s) => ({ ...s, loadingMessage: message })),
    setError: (error) => setState((s) => ({ ...s, error })),
    setResult: (result) => setState((s) => ({ ...s, result })),
    attemptSave,
    reset: () => setState(initialState),
  };

  return <AssessmentContext.Provider value={value}>{children}</AssessmentContext.Provider>;
}

export function useAssessmentContext(): AssessmentContextValue {
  const ctx = useContext(AssessmentContext);
  if (!ctx) throw new Error("useAssessmentContext must be used within an AssessmentProvider");
  return ctx;
}
