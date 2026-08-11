from pydantic import BaseModel, Field, field_validator

from app.schemas.common import DisclaimerBlock, IndicatorDetail, ModelStatus, RiskLevel


class TextAssessmentRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=20_000)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must not be blank")
        return value


class TextAssessmentResponse(BaseModel):
    risk_level: RiskLevel
    confidence: float = Field(..., ge=0.0, le=1.0)
    indicators: list[IndicatorDetail]
    embedding_dim: int
    model_status: ModelStatus
    disclaimer: DisclaimerBlock = DisclaimerBlock()
