import { useRef, useState, type ChangeEvent, type DragEvent } from "react";
import { CameraCapture } from "./CameraCapture";

interface ImageUploaderProps {
  file: File | null;
  onChange: (file: File | null) => void;
}

export function ImageUploader({ file, onChange }: ImageUploaderProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [showCamera, setShowCamera] = useState(false);
  const previewUrl = file ? URL.createObjectURL(file) : null;

  const handleFiles = (files: FileList | null) => {
    const picked = files?.[0];
    if (picked && picked.type.startsWith("image/")) {
      onChange(picked);
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    handleFiles(event.dataTransfer.files);
  };

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    handleFiles(event.target.files);
  };

  const handleCapture = (captured: File) => {
    onChange(captured);
    setShowCamera(false);
  };

  if (showCamera) {
    return <CameraCapture onCapture={handleCapture} onCancel={() => setShowCamera(false)} />;
  }

  return (
    <div>
      <div
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`cursor-pointer rounded-lg border-2 border-dashed p-6 text-center transition-colors ${
          isDragging ? "border-indigo-400 bg-indigo-50" : "border-slate-300 bg-slate-50 hover:bg-slate-100"
        }`}
      >
        {previewUrl ? (
          <img src={previewUrl} alt="Handwriting sample preview" className="mx-auto max-h-56 rounded" />
        ) : (
          <p className="text-sm text-slate-500">
            Drag and drop a handwriting image here, or click to browse.
          </p>
        )}
        <input ref={inputRef} type="file" accept="image/*" onChange={handleInputChange} className="hidden" />
      </div>

      <div className="mt-2 flex items-center gap-3">
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            setShowCamera(true);
          }}
          className="text-xs font-medium text-indigo-600 underline hover:no-underline"
        >
          Take photo with camera
        </button>
        {file && (
          <button
            type="button"
            onClick={() => onChange(null)}
            className="text-xs text-slate-500 underline hover:no-underline"
          >
            Remove image
          </button>
        )}
      </div>

      <p className="mt-2 text-xs text-slate-400">
        For the most reliable result, photograph a single line of handwriting with even lighting. This is a
        research prototype, not a diagnostic tool.
      </p>
    </div>
  );
}
