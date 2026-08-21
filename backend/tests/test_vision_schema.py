import pytest
from pydantic import ValidationError

from ml.vision.schemas import (
    ImageQuality,
    LLMConfidence,
    LLMModelStatus,
    LLMRiskLevel,
    LLMVisionAssessment,
)


def _valid_kwargs(**overrides) -> dict:
    kwargs = dict(
        risk_level=LLMRiskLevel.MODERATE,
        confidence=LLMConfidence.MODERATE,
        risk_score=0.5,
        observations=["Letter size varies across the sample."],
        possible_indicators=["inconsistent letter sizing"],
        image_quality=ImageQuality(adequate=True, issues=[]),
        limitations=["Single image, no handwriting-over-time comparison."],
        provider="gemini",
        model_name="gemini-2.5-flash",
    )
    kwargs.update(overrides)
    return kwargs


def test_valid_assessment_constructs():
    assessment = LLMVisionAssessment(**_valid_kwargs())
    assert assessment.risk_level == LLMRiskLevel.MODERATE
    assert assessment.model_status == LLMModelStatus.EXTERNAL_MULTIMODAL_AI
    assert assessment.disclaimer.text  # non-empty, fixed disclaimer present


def test_insufficient_evidence_is_a_valid_risk_level():
    assessment = LLMVisionAssessment(**_valid_kwargs(risk_level="insufficient_evidence"))
    assert assessment.risk_level == LLMRiskLevel.INSUFFICIENT_EVIDENCE


def test_invalid_risk_level_rejected():
    with pytest.raises(ValidationError):
        LLMVisionAssessment(**_valid_kwargs(risk_level="definitely_dysgraphia"))


@pytest.mark.parametrize("bad_score", [-0.01, 1.01, 2.0, -5.0])
def test_risk_score_out_of_range_rejected(bad_score):
    with pytest.raises(ValidationError):
        LLMVisionAssessment(**_valid_kwargs(risk_score=bad_score))


def test_image_quality_requires_adequate_field():
    with pytest.raises(ValidationError):
        ImageQuality(issues=["blurry"])


def test_round_trip_serialization():
    assessment = LLMVisionAssessment(**_valid_kwargs())
    reloaded = LLMVisionAssessment.model_validate_json(assessment.model_dump_json())
    assert reloaded == assessment
