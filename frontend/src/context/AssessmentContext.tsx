import { createContext, useContext, useState, type ReactNode } from "react";
import type { CombinedAssessmentResponse } from "../types/assessment";

interface AssessmentState {
  consentAcknowledged: boolean;
  imageFile: File | null;
  textSample: string;
  loading: boolean;
  error: string | null;
  result: CombinedAssessmentResponse | null;
}

interface AssessmentContextValue extends AssessmentState {
  setConsentAcknowledged: (value: boolean) => void;
  setImageFile: (file: File | null) => void;
  setTextSample: (text: string) => void;
  setLoading: (value: boolean) => void;
  setError: (error: string | null) => void;
  setResult: (result: CombinedAssessmentResponse | null) => void;
  reset: () => void;
}

const initialState: AssessmentState = {
  consentAcknowledged: false,
  imageFile: null,
  textSample: "",
  loading: false,
  error: null,
  result: null,
};

const AssessmentContext = createContext<AssessmentContextValue | undefined>(undefined);

export function AssessmentProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AssessmentState>(initialState);

  const value: AssessmentContextValue = {
    ...state,
    setConsentAcknowledged: (value) => setState((s) => ({ ...s, consentAcknowledged: value })),
    setImageFile: (file) => setState((s) => ({ ...s, imageFile: file })),
    setTextSample: (text) => setState((s) => ({ ...s, textSample: text })),
    setLoading: (value) => setState((s) => ({ ...s, loading: value })),
    setError: (error) => setState((s) => ({ ...s, error })),
    setResult: (result) => setState((s) => ({ ...s, result })),
    reset: () => setState(initialState),
  };

  return <AssessmentContext.Provider value={value}>{children}</AssessmentContext.Provider>;
}

export function useAssessmentContext(): AssessmentContextValue {
  const ctx = useContext(AssessmentContext);
  if (!ctx) throw new Error("useAssessmentContext must be used within an AssessmentProvider");
  return ctx;
}
