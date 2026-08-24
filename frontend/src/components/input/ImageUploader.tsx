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
        role="button"
        tabIndex={0}
        aria-label="Upload a handwriting image"
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`cursor-pointer rounded-lg border-2 border-dashed p-6 text-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
          isDragging ? "border-accent bg-accent/10" : "border-border bg-surface hover:bg-surface-elevated"
        }`}
      >
        {previewUrl ? (
          <img src={previewUrl} alt="Handwriting sample preview" className="mx-auto max-h-56 rounded" />
        ) : (
          <p className="text-sm text-text-secondary">
            Drag and drop a handwriting image here, or click to browse.
          </p>
        )}
        <input
          ref={inputRef}
          type="file"
          accept="image/*"
          onChange={handleInputChange}
          tabIndex={-1}
          aria-hidden="true"
          className="sr-only"
        />
      </div>

      <div className="mt-2 flex items-center gap-3">
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            setShowCamera(true);
          }}
          className="text-xs font-medium text-accent underline hover:no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded"
        >
          Take photo with camera
        </button>
        {file && (
          <button
            type="button"
            onClick={() => onChange(null)}
            className="text-xs text-text-secondary underline hover:no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded"
          >
            Remove image
          </button>
        )}
      </div>

      <p className="mt-2 text-xs text-text-muted">
        For the most reliable result, photograph a single line of handwriting with even lighting. This is a
        research prototype, not a diagnostic tool.
      </p>
    </div>
  );
}
