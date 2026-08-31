import type {
  ApiErrorPayload,
  CombinedAssessmentResponse,
  HandwritingAssessmentResponse,
  LLMVisionAssessment,
  TextAssessmentResponse,
} from "../types/assessment";

// Falls back to a same-origin relative URL, which the Vite dev server proxies
// to the backend (see server.proxy in vite.config.ts). This works unchanged
// whether the page is opened via localhost or a LAN IP/HTTPS on a phone, and
// avoids mixed-content blocking (an HTTPS page can't plain-fetch HTTP).
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as ApiErrorPayload | null;
    throw new Error(payload?.detail ?? `Request failed with status ${response.status}`);
  }
  return response.json() as Promise<T>;
}

// 2026-08-31: every assess/* call below used to be a plain fetch() with no
// timeout at all -- a hung Gemini call (or any other backend hang) spun
// forever, with no way out short of reloading the tab. This wraps every
// one of them the same way, not just the pathway that got reported.
// Deliberately a distinct mechanism from waitForBackendReady()'s own
// 180s deadline above: that's a polling loop that expects individual
// connection attempts to fail fast while the server is still starting, not
// a single long-running request -- wrapping it in this too would fight
// its own retry cadence.
const ASSESS_TIMEOUT_MS = 90000;

async function fetchWithTimeout(input: string, init: RequestInit): Promise<Response> {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), ASSESS_TIMEOUT_MS);
  try {
    return await fetch(input, { ...init, signal: controller.signal });
  } catch (err) {
    // Distinguishing "we gave up waiting" from a genuine network failure
    // (DNS, connection refused, ...) by whether OUR controller fired, not
    // by inspecting the thrown error's shape -- more reliable across fetch
    // implementations, same reasoning as dashboardData.ts's throwIfError().
    if (controller.signal.aborted) {
      throw new Error("This is taking longer than expected. The model may be slow to respond right now.");
    }
    throw err;
  } finally {
    clearTimeout(timeoutId);
  }
}

const HEALTH_POLL_INTERVAL_MS = 1000;
// CNN + DistilBERT + EasyOCR all load into memory on every fresh backend
// process start (not just downloaded once) -- on CPU-only hardware that
// routinely takes well over a minute, so give it real headroom before
// giving up.
const HEALTH_POLL_TIMEOUT_MS = 180000;

// On first launch the backend loads its models (CNN/DistilBERT/EasyOCR)
// before it accepts connections, which can take a while. A request that
// lands during that window fails at the connection level with a generic
// "Failed to fetch" instead of a useful error, so we wait for /health to
// report models_loaded before sending the real request. Connection
// failures here mean "not listening yet", not a real error -- keep polling.
export async function waitForBackendReady(): Promise<void> {
  const deadline = Date.now() + HEALTH_POLL_TIMEOUT_MS;
  let lastLoadError: string | null = null;
  for (;;) {
    try {
      const response = await fetch(`${API_BASE_URL}/health`);
      if (response.ok) {
        const payload = (await response.json().catch(() => null)) as {
          models_loaded?: boolean;
          models_load_error?: string | null;
        } | null;
        if (payload?.models_loaded) return;
        lastLoadError = payload?.models_load_error ?? null;
      }
    } catch {
      // Backend not accepting connections yet -- keep polling.
    }
    if (Date.now() >= deadline) {
      throw new Error(
        lastLoadError
          ? `The analysis server failed to start: ${lastLoadError}`
          : "The analysis server is taking longer than expected to start. Please try again.",
      );
    }
    await new Promise((resolve) => setTimeout(resolve, HEALTH_POLL_INTERVAL_MS));
  }
}

export async function postHandwriting(file: File): Promise<HandwritingAssessmentResponse> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetchWithTimeout(`${API_BASE_URL}/assess/handwriting`, {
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
  const response = await fetchWithTimeout(`${API_BASE_URL}/assess/handwriting-llm`, {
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
  const response = await fetchWithTimeout(`${API_BASE_URL}/assess/vision`, {
    method: "POST",
    body: formData,
  });
  return handleResponse<LLMVisionAssessment>(response);
}

export async function postText(text: string): Promise<TextAssessmentResponse> {
  const response = await fetchWithTimeout(`${API_BASE_URL}/assess/text`, {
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
  const response = await fetchWithTimeout(`${API_BASE_URL}/assess/combined`, {
    method: "POST",
    body: formData,
  });
  return handleResponse<CombinedAssessmentResponse>(response);
}
