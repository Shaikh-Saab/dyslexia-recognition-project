import io

import pytest
from PIL import Image

from ml.cnn.inference import CNNOutput
from ml.vision.cnn_provider import CnnVisionProvider
from ml.vision.schemas import LLMConfidence, LLMModelStatus, LLMRiskLevel


def _synthetic_png_bytes(size=(64, 64)) -> bytes:
    image = Image.new("RGB", size, color=(200, 200, 200))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_no_detectable_text_returns_insufficient_evidence_without_calling_cnn(monkeypatch):
    monkeypatch.setattr("ml.vision.cnn_provider.has_detectable_text", lambda image: False)

    def _fail_if_called(*args, **kwargs):
        raise AssertionError("predict_image should not be called when no text is detected")

    monkeypatch.setattr("ml.vision.cnn_provider.predict_image", _fail_if_called)

    provider = CnnVisionProvider(checkpoint_path=None)
    result = provider.assess_image(_synthetic_png_bytes(), "image/png")

    assert result.risk_level == LLMRiskLevel.INSUFFICIENT_EVIDENCE
    assert result.confidence == LLMConfidence.LOW
    assert result.image_quality.adequate is False
    assert result.provider == "cnn"
    assert result.model_status == LLMModelStatus.LOCAL_CNN


@pytest.mark.parametrize(
    "predicted_class,expected_risk_level",
    [
        ("low_potential_dysgraphia", LLMRiskLevel.LOW),
        ("potential_dysgraphia", LLMRiskLevel.HIGH),
    ],
)
def test_predicted_class_maps_to_risk_level(monkeypatch, predicted_class, expected_risk_level):
    monkeypatch.setattr("ml.vision.cnn_provider.has_detectable_text", lambda image: True)
    fake_output = CNNOutput(
        class_probabilities={"low_potential_dysgraphia": 0.1, "potential_dysgraphia": 0.9}
        if predicted_class == "potential_dysgraphia"
        else {"low_potential_dysgraphia": 0.9, "potential_dysgraphia": 0.1},
        predicted_class=predicted_class,
        confidence=0.9,
    )
    monkeypatch.setattr("ml.vision.cnn_provider.predict_image", lambda image_bytes, checkpoint_path=None: fake_output)

    provider = CnnVisionProvider(checkpoint_path=None)
    result = provider.assess_image(_synthetic_png_bytes(), "image/png")

    assert result.risk_level == expected_risk_level
    assert result.confidence == LLMConfidence.HIGH  # 0.9 confidence -> HIGH bucket


def test_provider_model_name_and_disclaimer_are_always_server_set(monkeypatch):
    monkeypatch.setattr("ml.vision.cnn_provider.has_detectable_text", lambda image: True)
    fake_output = CNNOutput(
        class_probabilities={"low_potential_dysgraphia": 0.8, "potential_dysgraphia": 0.2},
        predicted_class="low_potential_dysgraphia",
        confidence=0.8,
    )
    monkeypatch.setattr("ml.vision.cnn_provider.predict_image", lambda image_bytes, checkpoint_path=None: fake_output)

    provider = CnnVisionProvider(checkpoint_path="models/cnn/handwriting_cnn_leakage_free_best.pt")
    result = provider.assess_image(_synthetic_png_bytes(), "image/png")

    assert result.provider == "cnn"
    assert result.model_name == "handwriting-cnn-handwriting_cnn_leakage_free_best"
    assert "general-purpose multimodal AI model" not in result.disclaimer.text
    assert "convolutional neural network" in result.disclaimer.text


def test_untrained_backbone_model_name_when_no_checkpoint(monkeypatch):
    monkeypatch.setattr("ml.vision.cnn_provider.has_detectable_text", lambda image: True)
    fake_output = CNNOutput(
        class_probabilities={"low_potential_dysgraphia": 0.5, "potential_dysgraphia": 0.5},
        predicted_class="low_potential_dysgraphia",
        confidence=0.5,
    )
    monkeypatch.setattr("ml.vision.cnn_provider.predict_image", lambda image_bytes, checkpoint_path=None: fake_output)

    provider = CnnVisionProvider(checkpoint_path=None)
    result = provider.assess_image(_synthetic_png_bytes(), "image/png")
    assert result.model_name == "handwriting-cnn-untrained-backbone"
