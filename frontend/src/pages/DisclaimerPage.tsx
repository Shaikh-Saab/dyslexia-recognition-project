import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "../components/common/Button";
import { useAssessmentContext } from "../context/AssessmentContext";

export function DisclaimerPage() {
  const navigate = useNavigate();
  const { setConsentAcknowledged } = useAssessmentContext();
  const [checked, setChecked] = useState(false);

  const handleContinue = () => {
    setConsentAcknowledged(true);
    navigate("/input");
  };

  return (
    <div className="mx-auto flex max-w-2xl flex-1 flex-col justify-center px-6 py-16">
      <h1 className="text-2xl font-bold text-slate-900">Before you continue</h1>
      <div className="mt-4 space-y-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
        <p>
          This tool provides an <strong>AI-generated preliminary risk screening</strong>, based on handwriting and/or
          writing-sample patterns. It is <strong>not a medical or clinical diagnosis</strong>.
        </p>
        <p>
          Results should be treated as an early indicator only. Please consult a qualified educational psychologist
          or medical professional for a formal evaluation.
        </p>
        <p>
          Uploaded samples are processed in memory to generate your result and are <strong>not stored</strong> by
          default.
        </p>
      </div>
      <label className="mt-6 flex items-start gap-2 text-sm text-slate-700">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => setChecked(e.target.checked)}
          className="mt-1 h-4 w-4"
        />
        I understand this is not a diagnosis, and I consent to submitting a sample for AI-based screening.
      </label>
      <Button className="mt-6 self-start" disabled={!checked} onClick={handleContinue}>
        Continue
      </Button>
    </div>
  );
}
