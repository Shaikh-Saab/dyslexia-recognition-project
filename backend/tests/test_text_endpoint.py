from fastapi.testclient import TestClient

from app.main import app


def test_assess_text_returns_valid_response_shape():
    with TestClient(app) as client:
        response = client.post("/assess/text", json={"text": "The quick brown fox jumps over the lazy dog."})
        assert response.status_code == 200
        body = response.json()
        assert body["risk_level"] in {"low", "moderate", "high"}
        assert 0.0 <= body["confidence"] <= 1.0
        assert body["model_status"] == "pretrained_heuristic"
        assert len(body["indicators"]) > 0
        assert "disclaimer" in body and "diagnosis" in body["disclaimer"]["text"].lower()


def test_assess_text_rejects_blank_text():
    with TestClient(app) as client:
        response = client.post("/assess/text", json={"text": "   "})
        assert response.status_code == 422
