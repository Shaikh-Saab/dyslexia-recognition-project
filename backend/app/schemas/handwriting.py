from pydantic import BaseModel, Field

from app.schemas.common import DisclaimerBlock, IndicatorDetail, ModelStatus, RiskLevel


class HandwritingAssessmentResponse(BaseModel):
    risk_level: RiskLevel
    confidence: float = Field(..., ge=0.0, le=1.0, description="Softmax probability of the predicted class.")
    class_probabilities: dict[str, float]
    indicators: list[IndicatorDetail]
    model_status: ModelStatus
    disclaimer: DisclaimerBlock = DisclaimerBlock()
