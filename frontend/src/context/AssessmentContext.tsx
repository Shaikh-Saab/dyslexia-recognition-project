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
  // Attempts to persist a screening. Takes the result and reference as
  // PARAMETERS, not read back out of context state -- see the 2026-08-31
  // bugfix note above the implementation for why that distinction is load-
  // bearing, not stylistic. A no-op (leaves saveStatus untouched) if the
  // result isn't a vision assessment -- see docs/progress.md for why the
  // CNN/text pathway is deliberately never saved. Exposed on the context,
  // not just called internally after a fresh assessment, so ResultsPage's
  // "Retry" can call the exact same path rather than duplicating it.
  attemptSave: (result: AssessmentResult, reference: string) => Promise<void>;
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

  // 2026-08-31 bugfix: this used to read `const { result, reference } =
  // state;` instead of taking them as parameters -- a plain closure over
  // `state`, captured once when useAssessment.ts's runAssessment() was
  // created (at AnalysisPage's mount, via its hasStarted-guarded effect),
  // BEFORE that same run's setResult(result) had ever fired. Because a JS
  // closure over a destructured `const` never sees a later reassignment of
  // that binding -- no matter how many re-renders happen elsewhere in the
  // meantime -- runAssessment's own `await attemptSave()` call was
  // permanently stuck reading whatever `result` was AT MOUNT, not the
  // fresh one it had just received two lines earlier in the same function.
  // Confirmed empirically (an isolated closure reproduction, not just
  // reasoned about) before this fix went in.
  //
  // Concretely, this produced two silent failure shapes depending on what
  // was in context at mount: (a) a genuinely fresh run (result already
  // null) made the `!result` guard fire every time -- attemptSave() always
  // no-opped, saveStatus never left "idle", no error, no network request,
  // nothing to see in the console -- exactly the swallowed-error shape
  // that's now bitten this project four times; or (b) a stale, never-reset
  // result left over from a PREVIOUS run (context isn't cleared by simply
  // navigating back to /input -- only reset() does that) made the guard
  // pass, and it would save that OLD result under whatever reference
  // happened to be current at this run's mount -- a real insert, but of
  // the wrong data.
  //
  // Taking `result`/`reference` as parameters instead removes the closure
  // entirely: useAssessment.ts now passes the exact local `result` it just
  // received from postVision()/postCombined() moments earlier in the same
  // function, not something read back out of a snapshot. `user`/`profile`
  // below are still read from this closure -- acceptable, since neither
  // changes mid-analysis in the normal case, unlike `result`, which this
  // function's entire job is to react to the moment it changes.
  const attemptSave = async (result: AssessmentResult, reference: string): Promise<void> => {
    if (!isVisionAssessment(result)) return;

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
