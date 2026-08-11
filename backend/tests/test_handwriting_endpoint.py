import io

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app


def _synthetic_png_bytes(size=(64, 64)) -> bytes:
    image = Image.new("RGB", size, color=(200, 200, 200))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_assess_handwriting_returns_valid_response_shape():
    with TestClient(app) as client:
        files = {"file": ("sample.png", _synthetic_png_bytes(), "image/png")}
        response = client.post("/assess/handwriting", files=files)
        assert response.status_code == 200
        body = response.json()
        assert body["risk_level"] in {"low", "moderate", "high"}
        assert body["model_status"] == "untrained_backbone"
        assert set(body["class_probabilities"]) == {"low_risk", "moderate_risk", "high_risk"}
        assert abs(sum(body["class_probabilities"].values()) - 1.0) < 1e-4


def test_assess_handwriting_rejects_non_image_content_type():
    with TestClient(app) as client:
        files = {"file": ("sample.txt", b"not an image", "text/plain")}
        response = client.post("/assess/handwriting", files=files)
        assert response.status_code == 400
        assert response.json()["error_code"] == "invalid_image"
