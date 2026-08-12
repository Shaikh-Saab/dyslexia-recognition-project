import { useEffect, useRef, useState } from "react";
import { Button } from "../common/Button";

interface CameraCaptureProps {
  onCapture: (file: File) => void;
  onCancel: () => void;
}

export function CameraCapture({ onCapture, onCancel }: CameraCaptureProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;

    if (!navigator.mediaDevices?.getUserMedia) {
      setError(
        "Camera access isn't available in this browser context. It requires HTTPS " +
          "(or http://localhost) — if you opened this on your phone via a LAN IP, try " +
          "the file upload option instead."
      );
      return;
    }

    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: "environment" }, audio: false })
      .then((stream) => {
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
        setReady(true);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        const name = err instanceof Error ? err.name : "";
        if (name === "NotAllowedError") {
          setError("Camera permission was denied. Allow camera access and try again.");
        } else if (name === "NotFoundError") {
          setError("No camera was found on this device.");
        } else {
          setError("Couldn't access the camera. Try the file upload option instead.");
        }
      });

    return () => {
      cancelled = true;
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    };
  }, []);

  const handleCapture = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) return;

    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        onCapture(new File([blob], `camera-capture-${Date.now()}.jpg`, { type: "image/jpeg" }));
      },
      "image/jpeg",
      0.92
    );
  };

  if (error) {
    return (
      <div className="rounded-lg border-2 border-dashed border-slate-300 bg-slate-50 p-6 text-center">
        <p className="text-sm text-red-600">{error}</p>
        <Button variant="secondary" className="mt-3" onClick={onCancel}>
          Back to upload
        </Button>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-lg border-2 border-slate-300 bg-slate-900">
      <video
        ref={videoRef}
        autoPlay
        playsInline
        muted
        className="mx-auto max-h-72 w-full object-contain"
      />
      <div className="flex items-center justify-center gap-3 bg-slate-100 p-3">
        <Button onClick={handleCapture} disabled={!ready}>
          Capture
        </Button>
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}
