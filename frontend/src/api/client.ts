import type {
  ApiErrorPayload,
  CombinedAssessmentResponse,
  HandwritingAssessmentResponse,
  LLMVisionAssessment,
  TextAssessmentResponse,
} from "../types/assessment";

// Falls back to whichever host served this page (localhost on the PC,
// or a LAN IP when opened on a phone) so it works without extra config.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? `http://${window.location.hostname}:8000`;

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as ApiErrorPayload | null;
    throw new Error(payload?.detail ?? `Request failed with status ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export async function postHandwriting(file: File): Promise<HandwritingAssessmentResponse> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(`${API_BASE_URL}/assess/handwriting`, {
    method: "POST",
    body: formData,
  });
  return handleResponse<HandwritingAssessmentResponse>(response);
}

// Phase 7 (experimental): sends the image to the LLM vision pathway instead
// of the CNN. Separate from postHandwriting above -- the CNN pathway is
// untouched by this addition.
export async function postHandwritingLlm(file: File): Promise<LLMVisionAssessment> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(`${API_BASE_URL}/assess/handwriting-llm`, {
    method: "POST",
    body: formData,
  });
  return handleResponse<LLMVisionAssessment>(response);
}

// Provider-configurable vision assessment (defaults to Gemini/frozen Prompt B
// server-side -- see backend UNIFIED_VISION_PROVIDER). Used by the main flow
// for image-only submissions, since the CNN was shown to collapse into a
// near-constant-positive classifier on realistic photos.
export async function postVision(file: File): Promise<LLMVisionAssessment> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(`${API_BASE_URL}/assess/vision`, {
    method: "POST",
    body: formData,
  });
  return handleResponse<LLMVisionAssessment>(response);
}

export async function postText(text: string): Promise<TextAssessmentResponse> {
  const response = await fetch(`${API_BASE_URL}/assess/text`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  return handleResponse<TextAssessmentResponse>(response);
}

export async function postCombined(file: File | null, text: string | null): Promise<CombinedAssessmentResponse> {
  const formData = new FormData();
  if (file) formData.append("file", file);
  if (text) formData.append("text", text);
  const response = await fetch(`${API_BASE_URL}/assess/combined`, {
    method: "POST",
    body: formData,
  });
  return handleResponse<CombinedAssessmentResponse>(response);
}
