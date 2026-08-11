from pydantic import BaseModel, Field

from app.schemas.common import DisclaimerBlock, IndicatorDetail, ModelStatus, RiskLevel


class HandwritingAssessmentResponse(BaseModel):
    predicted_class: str = Field(
        ..., description="The model's raw predicted class label, e.g. 'potential_dysgraphia' or "
        "'low_potential_dysgraphia' -- verbatim, never renamed/reframed as a different condition."
    )
    risk_level: RiskLevel = Field(
        ..., description="Low/moderate/high badge derived from predicted_class, for UI/fusion compatibility only."
    )
    confidence: float = Field(..., ge=0.0, le=1.0, description="Softmax probability of the predicted class.")
    class_probabilities: dict[str, float]
    indicators: list[IndicatorDetail]
    model_status: ModelStatus
    disclaimer: DisclaimerBlock = DisclaimerBlock()
