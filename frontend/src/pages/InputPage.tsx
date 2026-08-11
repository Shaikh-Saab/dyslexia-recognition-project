import { useNavigate } from "react-router-dom";
import { Button } from "../components/common/Button";
import { ImageUploader } from "../components/input/ImageUploader";
import { TextSampleInput } from "../components/input/TextSampleInput";
import { useAssessmentContext } from "../context/AssessmentContext";

export function InputPage() {
  const navigate = useNavigate();
  const { imageFile, setImageFile, textSample, setTextSample } = useAssessmentContext();

  const canSubmit = imageFile !== null || textSample.trim().length > 0;

  return (
    <div className="mx-auto flex max-w-2xl flex-1 flex-col px-6 py-12">
      <h1 className="text-2xl font-bold text-slate-900">Submit a sample</h1>
      <p className="mt-1 text-sm text-slate-500">
        Provide a handwriting image, a written text sample, or both. At least one is required.
      </p>

      <div className="mt-6">
        <h2 className="mb-2 text-sm font-semibold text-slate-700">Handwriting image</h2>
        <ImageUploader file={imageFile} onChange={setImageFile} />
      </div>

      <div className="mt-6">
        <h2 className="mb-2 text-sm font-semibold text-slate-700">Written text sample</h2>
        <TextSampleInput value={textSample} onChange={setTextSample} />
      </div>

      <Button className="mt-8 self-start" disabled={!canSubmit} onClick={() => navigate("/analysis")}>
        Run Assessment
      </Button>
    </div>
  );
}
