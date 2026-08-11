from enum import Enum

from pydantic import BaseModel, Field

DISCLAIMER_TEXT = (
    "This tool provides an AI-generated preliminary risk screening based on handwriting "
    "and/or writing-sample patterns. It is NOT a medical or clinical diagnosis. Results "
    "should be treated as an early indicator only — please consult a qualified educational "
    "psychologist or medical professional for a formal evaluation."
)


class RiskLevel(str, Enum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"


class ModelStatus(str, Enum):
    """Communicates how much to trust the numbers in a response."""

    UNTRAINED_BACKBONE = "untrained_backbone"
    PRETRAINED_HEURISTIC = "pretrained_heuristic"
    FINE_TUNED = "fine_tuned"


class IndicatorDetail(BaseModel):
    name: str = Field(..., description="Machine-readable indicator identifier, e.g. 'spelling_error_rate'.")
    value: float | None = Field(None, description="Raw measured value for this indicator, if numeric.")
    contribution: float = Field(..., ge=0.0, le=1.0, description="Normalized contribution to the overall risk score.")
    description: str = Field(..., description="Human-readable explanation of what this indicator means.")


class DisclaimerBlock(BaseModel):
    text: str = DISCLAIMER_TEXT
