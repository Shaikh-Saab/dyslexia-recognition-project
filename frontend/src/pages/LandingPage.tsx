import { useNavigate } from "react-router-dom";
import { Button } from "../components/common/Button";

export function LandingPage() {
  const navigate = useNavigate();

  return (
    <div className="mx-auto flex max-w-2xl flex-1 flex-col items-center justify-center px-6 py-16 text-center">
      <h1 className="text-3xl font-bold text-slate-900">Early Risk Assessment System</h1>
      <p className="mt-2 text-lg text-slate-600">for Learning Disabilities</p>
      <p className="mt-6 text-slate-600">
        An AI-assisted preliminary screening tool that analyzes handwriting and writing samples for potential
        indicators associated with dyslexia and ADHD — helping teachers and parents identify students who may
        benefit from further professional evaluation, earlier.
      </p>
      <p className="mt-4 text-sm text-slate-400">Aligned with UN Sustainable Development Goal 4: Quality Education.</p>
      <Button className="mt-8" onClick={() => navigate("/disclaimer")}>
        Start Assessment
      </Button>
    </div>
  );
}
