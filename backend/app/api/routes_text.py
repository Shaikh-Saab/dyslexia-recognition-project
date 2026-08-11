from fastapi import APIRouter

from app.schemas.text import TextAssessmentRequest, TextAssessmentResponse
from app.services.text_service import assess_text

router = APIRouter(tags=["text"])


@router.post("/assess/text", response_model=TextAssessmentResponse)
def assess_text_endpoint(payload: TextAssessmentRequest) -> TextAssessmentResponse:
    """Runs the NLP pipeline on a submitted writing sample and returns a risk assessment."""
    return assess_text(payload.text)
