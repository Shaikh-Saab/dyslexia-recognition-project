import logging

from app.schemas.combined import CombinedAssessmentResponse
from app.schemas.common import RiskLevel
from app.schemas.handwriting import HandwritingAssessmentResponse
from app.schemas.text import TextAssessmentResponse
from app.services.handwriting_service import assess_handwriting
from app.services.text_service import assess_text
from ml.fusion.decision import cnn_probabilities_to_score, combine_risk

logger = logging.getLogger(__name__)


def assess_combined(image_bytes: bytes | None, text: str | None) -> CombinedAssessmentResponse:
    if image_bytes is None and text is None:
        raise ValueError("At least one of an image or text sample must be provided")

    handwriting_result: HandwritingAssessmentResponse | None = None
    text_result: TextAssessmentResponse | None = None
    cnn_score: float | None = None
    nlp_score: float | None = None
    top_indicators: list[str] = []

    if image_bytes is not None:
        handwriting_result = assess_handwriting(image_bytes)
        cnn_score = cnn_probabilities_to_score(handwriting_result.class_probabilities)
        top_cnn_indicator = max(handwriting_result.indicators, key=lambda i: i.contribution)
        top_indicators.append(top_cnn_indicator.name)

    if text is not None:
        text_result = assess_text(text)
        nlp_score = text_result.confidence  # confidence field doubles as the heuristic risk score for text
        top_text_indicator = max(text_result.indicators, key=lambda i: i.contribution)
        top_indicators.append(top_text_indicator.name)

    fused = combine_risk(cnn_score, nlp_score, top_indicators)
    logger.info("fusion complete: risk_level=%s confidence=%.4f", fused.risk_level, fused.confidence)

    return CombinedAssessmentResponse(
        risk_level=RiskLevel(fused.risk_level),
        confidence=fused.confidence,
        fusion_explanation=fused.explanation,
        handwriting=handwriting_result,
        text=text_result,
    )
