from pydantic import BaseModel

from app.schemas.common import DisclaimerBlock, RiskLevel
from app.schemas.handwriting import HandwritingAssessmentResponse
from app.schemas.text import TextAssessmentResponse


class CombinedAssessmentResponse(BaseModel):
    risk_level: RiskLevel
    confidence: float
    fusion_explanation: str
    handwriting: HandwritingAssessmentResponse | None = None
    text: TextAssessmentResponse | None = None
    disclaimer: DisclaimerBlock = DisclaimerBlock()
