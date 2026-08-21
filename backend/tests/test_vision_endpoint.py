import io

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from ml.vision.base import (
    VisionProviderConfigError,
    VisionProviderInvalidOutput,
    VisionProviderRateLimited,
    VisionProviderRefused,
    VisionProviderTimeout,
)
from ml.vision.schemas import ImageQuality, LLMConfidence, LLMRiskLevel, LLMVisionAssessment


def _synthetic_png_bytes(size=(64, 64)) -> bytes:
    image = Image.new("RGB", size, color=(200, 200, 200))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _sample_assessment() -> LLMVisionAssessment:
    return LLMVisionAssessment(
        risk_level=LLMRiskLevel.MODERATE,
        confidence=LLMConfidence.MODERATE,
        risk_score=0.42,
        observations=["Letter size is inconsistent across the sample."],
        possible_indicators=["inconsistent letter sizing"],
        image_quality=ImageQuality(adequate=True, issues=[]),
        limitations=["Single static image; no motion/pressure data."],
        provider="gemini",
        model_name="gemini-2.5-flash",
    )


def test_successful_mocked_response_shape(fake_vision_provider):
    fake_vision_provider.result = _sample_assessment()
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting-llm", files=files)
    assert response.status_code == 200
    body = response.json()
    assert body["risk_level"] == "moderate"
    assert body["model_status"] == "external_multimodal_ai"
    assert body["provider"] == "gemini"
    assert body["disclaimer"]["text"]
    assert fake_vision_provider.calls  # the fake was actually invoked


def test_insufficient_evidence_response_is_valid(fake_vision_provider):
    fake_vision_provider.result = LLMVisionAssessment(
        risk_level=LLMRiskLevel.INSUFFICIENT_EVIDENCE,
        confidence=LLMConfidence.LOW,
        risk_score=0.0,
        observations=[],
        possible_indicators=[],
        image_quality=ImageQuality(adequate=False, issues=["image is too blurry to read"]),
        limitations=["Could not assess -- insufficient legible handwriting."],
        provider="gemini",
        model_name="gemini-2.5-flash",
    )
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting-llm", files=files)
    assert response.status_code == 200
    assert response.json()["risk_level"] == "insufficient_evidence"


def test_rejects_non_image_content_type(fake_vision_provider):
    with TestClient(app) as client:
        files = {"file": ("sample.txt", b"not an image", "text/plain")}
        response = client.post("/assess/handwriting-llm", files=files)
    assert response.status_code == 400
    assert response.json()["error_code"] == "invalid_image"
    assert not fake_vision_provider.calls  # never reached the provider


def test_rejects_empty_file(fake_vision_provider):
    with TestClient(app) as client:
        files = {"file": ("sample.png", b"", "image/png")}
        response = client.post("/assess/handwriting-llm", files=files)
    assert response.status_code == 400
    assert response.json()["error_code"] == "invalid_image"


def test_missing_api_key_maps_to_service_unavailable(fake_vision_provider):
    fake_vision_provider.error = VisionProviderConfigError("GEMINI_API_KEY is not configured.")
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting-llm", files=files)
    assert response.status_code == 503
    body = response.json()
    assert body["error_code"] == "vision_provider_not_configured"
    assert "GEMINI_API_KEY" not in response.text
    assert "gemini_api_key" not in response.text.lower().replace("vision_provider_not_configured", "")


def test_timeout_maps_to_504(fake_vision_provider):
    fake_vision_provider.error = VisionProviderTimeout("deadline exceeded")
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting-llm", files=files)
    assert response.status_code == 504
    assert response.json()["error_code"] == "vision_provider_timeout"


def test_rate_limit_maps_to_429(fake_vision_provider):
    fake_vision_provider.error = VisionProviderRateLimited("quota exceeded")
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting-llm", files=files)
    assert response.status_code == 429
    assert response.json()["error_code"] == "vision_provider_rate_limited"


def test_invalid_output_maps_to_502(fake_vision_provider):
    fake_vision_provider.error = VisionProviderInvalidOutput("could not parse response")
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting-llm", files=files)
    assert response.status_code == 502
    assert response.json()["error_code"] == "vision_invalid_response"


def test_refusal_maps_to_502_generic_unavailable(fake_vision_provider):
    fake_vision_provider.error = VisionProviderRefused("safety block")
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting-llm", files=files)
    assert response.status_code == 502
    assert response.json()["error_code"] == "vision_provider_unavailable"
    assert "safety block" not in response.text  # raw provider reason never surfaced verbatim


def test_no_stack_trace_or_internal_detail_leaked_on_unexpected_error(fake_vision_provider):
    fake_vision_provider.error = RuntimeError("some internal SDK detail with a fake key sk-12345")
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting-llm", files=files)
    assert response.status_code == 502
    assert "sk-12345" not in response.text
    assert "Traceback" not in response.text


def test_existing_handwriting_endpoint_unaffected(fake_vision_provider):
    # Regression check: the CNN pathway never touches the new vision service.
    # (Response shape/status for /assess/handwriting itself is covered by
    # test_handwriting_endpoint.py -- this only asserts no cross-wiring.)
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting", files=files)
    assert response.status_code != 500
    assert not fake_vision_provider.calls


def test_health_reports_vision_provider_configured_flag():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert "vision_provider_configured" in body
    assert isinstance(body["vision_provider_configured"], bool)
