import logging

from app.core.exceptions import InvalidImageError
from app.schemas.common import IndicatorDetail, ModelStatus, RiskLevel
from app.schemas.handwriting import HandwritingAssessmentResponse
from ml.cnn.inference import CNNOutput, predict_image

logger = logging.getLogger(__name__)

_CLASS_TO_RISK_LEVEL = {
    "low_risk": RiskLevel.LOW,
    "moderate_risk": RiskLevel.MODERATE,
    "high_risk": RiskLevel.HIGH,
}


def _class_probabilities_to_indicators(class_probabilities: dict[str, float]) -> list[IndicatorDetail]:
    return [
        IndicatorDetail(
            name=f"cnn_class_probability_{class_name}",
            value=probability,
            contribution=probability,
            description=(
                f"Probability mass assigned to the '{class_name}' class by the handwriting CNN. "
                "The classification head is untrained, so this reflects the model's current "
                "architecture behavior rather than a learned handwriting characteristic."
            ),
        )
        for class_name, probability in class_probabilities.items()
    ]


def run_cnn_inference(image_bytes: bytes) -> CNNOutput:
    try:
        return predict_image(image_bytes)
    except ValueError as exc:
        raise InvalidImageError(str(exc)) from exc


def assess_handwriting(image_bytes: bytes) -> HandwritingAssessmentResponse:
    cnn_output = run_cnn_inference(image_bytes)
    logger.info("handwriting inference complete: predicted_class=%s confidence=%.4f",
                cnn_output.predicted_class, cnn_output.confidence)

    return HandwritingAssessmentResponse(
        risk_level=_CLASS_TO_RISK_LEVEL[cnn_output.predicted_class],
        confidence=cnn_output.confidence,
        class_probabilities=cnn_output.class_probabilities,
        indicators=_class_probabilities_to_indicators(cnn_output.class_probabilities),
        model_status=ModelStatus.UNTRAINED_BACKBONE,
    )
