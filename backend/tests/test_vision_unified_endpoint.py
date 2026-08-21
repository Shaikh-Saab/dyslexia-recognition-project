import io
import inspect

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from ml.vision.base import VisionProviderTimeout
from ml.vision.schemas import ImageQuality, LLMConfidence, LLMRiskLevel, LLMVisionAssessment


def _synthetic_png_bytes(size=(64, 64)) -> bytes:
    image = Image.new("RGB", size, color=(200, 200, 200))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _sample_assessment() -> LLMVisionAssessment:
    return LLMVisionAssessment(
        risk_level=LLMRiskLevel.LOW,
        confidence=LLMConfidence.HIGH,
        risk_score=0.1,
        observations=["placeholder observation"],
        possible_indicators=[],
        image_quality=ImageQuality(adequate=True, issues=[]),
        limitations=[],
        provider="cnn",
        model_name="handwriting-cnn-test",
    )


def test_successful_mocked_response_shape(fake_unified_vision_provider):
    fake_unified_vision_provider.result = _sample_assessment()
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/vision", files=files)
    assert response.status_code == 200
    body = response.json()
    assert body["risk_level"] == "low"
    assert body["provider"] == "cnn"
    assert fake_unified_vision_provider.calls


def test_rejects_non_image_content_type(fake_unified_vision_provider):
    with TestClient(app) as client:
        files = {"file": ("sample.txt", b"not an image", "text/plain")}
        response = client.post("/assess/vision", files=files)
    assert response.status_code == 400
    assert response.json()["error_code"] == "invalid_image"
    assert not fake_unified_vision_provider.calls


def test_rejects_empty_file(fake_unified_vision_provider):
    with TestClient(app) as client:
        files = {"file": ("sample.png", b"", "image/png")}
        response = client.post("/assess/vision", files=files)
    assert response.status_code == 400
    assert response.json()["error_code"] == "invalid_image"


def test_provider_error_mapped_cleanly(fake_unified_vision_provider):
    fake_unified_vision_provider.error = VisionProviderTimeout("deadline exceeded")
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/vision", files=files)
    assert response.status_code == 504
    assert response.json()["error_code"] == "vision_provider_timeout"


def test_label_leakage_integrity_call_shape(fake_unified_vision_provider):
    """Hard requirement (spec section 9): the provider call must be
    structurally incapable of receiving a dataset label -- assert the fake
    provider only ever received (image_bytes, mime_type), nothing else."""
    fake_unified_vision_provider.result = _sample_assessment()
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        client.post("/assess/vision", files=files)
    assert len(fake_unified_vision_provider.calls) == 1
    call = fake_unified_vision_provider.calls[0]
    assert len(call) == 2  # exactly (image_bytes, mime_type)
    assert isinstance(call[0], bytes)
    assert isinstance(call[1], str)


def test_existing_endpoints_unaffected(fake_unified_vision_provider):
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting-llm", files=files)
    # Neither endpoint should touch the unified provider's fake.
    assert response.status_code != 500
    assert not fake_unified_vision_provider.calls


def test_assess_image_signature_has_no_label_parameter():
    """Structural guarantee, mirrored from Phase 7: the low-level vision
    service call cannot accept a dataset label at all."""
    from ml.vision.service import assess_image

    params = list(inspect.signature(assess_image).parameters)
    assert params == ["provider", "image_bytes", "mime_type"]
