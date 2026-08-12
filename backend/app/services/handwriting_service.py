import io
import logging
from functools import lru_cache
from pathlib import Path

from PIL import Image

from app.config import get_settings
from app.core.exceptions import InvalidImageError, NoTextDetectedError
from app.schemas.common import IndicatorDetail, ModelStatus, RiskLevel
from app.schemas.handwriting import HandwritingAssessmentResponse
from ml.cnn.inference import CNNOutput, predict_image
from ml.ocr.detection import has_detectable_text

logger = logging.getLogger(__name__)

# backend/app/services/handwriting_service.py -> repo_root
_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_CHECKPOINT_PATH = _REPO_ROOT / "models" / "cnn" / "handwriting_cnn_best.pt"

# Used only to color-code the existing low/moderate/high risk-badge UI and the
# experimental multimodal fusion score -- the model's real, unrenamed
# prediction is always carried verbatim in `predicted_class` below. This
# dataset is a *dysgraphia* dataset; nothing here recasts it as dyslexia.
_CLASS_TO_RISK_LEVEL = {
    "low_potential_dysgraphia": RiskLevel.LOW,
    "potential_dysgraphia": RiskLevel.HIGH,
}


@lru_cache
def resolve_checkpoint_path() -> str | None:
    """Decides which trained checkpoint (if any) inference should use.

    Priority: explicit CNN_MODEL_PATH env var, else the default location
    train.py saves to, else None (falls back to the untrained backbone).
    Cached so the resolution (and therefore the underlying model load, which
    is itself cached by ml.cnn.inference.get_cnn_model) happens once per
    process -- the model is never reloaded/retrained on each request.
    """
    settings = get_settings()
    if settings.cnn_model_path:
        candidate = Path(settings.cnn_model_path)
        if not candidate.is_absolute():
            candidate = (_REPO_ROOT / candidate).resolve()
        if candidate.exists():
            return str(candidate)
        logger.warning("CNN_MODEL_PATH=%s does not exist; falling back to default checkpoint lookup.", candidate)

    if _DEFAULT_CHECKPOINT_PATH.exists():
        return str(_DEFAULT_CHECKPOINT_PATH)

    return None


def current_model_status() -> ModelStatus:
    return ModelStatus.FINE_TUNED if resolve_checkpoint_path() else ModelStatus.UNTRAINED_BACKBONE


def _class_probabilities_to_indicators(class_probabilities: dict[str, float]) -> list[IndicatorDetail]:
    return [
        IndicatorDetail(
            name=f"cnn_class_probability_{class_name}",
            value=probability,
            contribution=probability,
            description=f"Probability mass assigned to the '{class_name}' class by the handwriting CNN.",
        )
        for class_name, probability in class_probabilities.items()
    ]


def run_cnn_inference(image_bytes: bytes) -> CNNOutput:
    try:
        return predict_image(image_bytes, checkpoint_path=resolve_checkpoint_path())
    except ValueError as exc:
        raise InvalidImageError(str(exc)) from exc


def _ensure_text_detected(image_bytes: bytes) -> None:
    """Rejects uploads with no text/handwriting-shaped regions at all (a
    photo of a random object, a blank page) before spending a CNN call on
    content it was never going to meaningfully assess."""
    try:
        image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as exc:
        raise InvalidImageError(f"Could not decode image: {exc}") from exc

    if not has_detectable_text(image):
        raise NoTextDetectedError(
            "We couldn't detect any handwriting or text in this image. "
            "Please try again with a clearer photo of handwritten text."
        )


def assess_handwriting(image_bytes: bytes) -> HandwritingAssessmentResponse:
    _ensure_text_detected(image_bytes)
    cnn_output = run_cnn_inference(image_bytes)
    model_status = current_model_status()
    logger.info(
        "handwriting inference complete: predicted_class=%s confidence=%.4f model_status=%s",
        cnn_output.predicted_class, cnn_output.confidence, model_status.value,
    )

    return HandwritingAssessmentResponse(
        predicted_class=cnn_output.predicted_class,
        risk_level=_CLASS_TO_RISK_LEVEL[cnn_output.predicted_class],
        confidence=cnn_output.confidence,
        class_probabilities=cnn_output.class_probabilities,
        indicators=_class_probabilities_to_indicators(cnn_output.class_probabilities),
        model_status=model_status,
    )
