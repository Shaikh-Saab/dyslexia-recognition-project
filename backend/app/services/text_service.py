import logging

from app.schemas.common import IndicatorDetail, ModelStatus, RiskLevel
from app.schemas.text import TextAssessmentResponse
from ml.fusion.decision import score_to_risk_level
from ml.nlp.inference import FEATURE_WEIGHTS, NLPOutput, analyze_text

logger = logging.getLogger(__name__)

_INDICATOR_DESCRIPTIONS = {
    "spelling_error_rate": "Proportion of words not found in a standard dictionary.",
    "repetition_ratio": "Proportion of words that immediately repeat the previous word.",
    "avg_sentence_length": "Average number of words per sentence.",
    "sentence_length_variance": "Variance in sentence length, a proxy for structural consistency.",
}


def _features_to_indicators(features) -> list[IndicatorDetail]:
    indicators = []
    for field_name in ("spelling_error_rate", "repetition_ratio", "avg_sentence_length", "sentence_length_variance"):
        indicators.append(
            IndicatorDetail(
                name=field_name,
                value=getattr(features, field_name),
                contribution=FEATURE_WEIGHTS.get(field_name, 0.0),
                description=_INDICATOR_DESCRIPTIONS[field_name],
            )
        )
    return indicators


def run_nlp_inference(text: str) -> NLPOutput:
    return analyze_text(text)


def assess_text(text: str) -> TextAssessmentResponse:
    nlp_output = run_nlp_inference(text)
    risk_level = RiskLevel(score_to_risk_level(nlp_output.risk_score))
    logger.info("text inference complete: risk_score=%.4f risk_level=%s", nlp_output.risk_score, risk_level.value)

    return TextAssessmentResponse(
        risk_level=risk_level,
        confidence=nlp_output.risk_score,
        indicators=_features_to_indicators(nlp_output.features),
        embedding_dim=nlp_output.embedding_dim,
        model_status=ModelStatus.PRETRAINED_HEURISTIC,
    )
