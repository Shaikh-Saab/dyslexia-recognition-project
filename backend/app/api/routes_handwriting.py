from fastapi import APIRouter, UploadFile

from app.config import get_settings
from app.core.exceptions import InvalidImageError
from app.schemas.handwriting import HandwritingAssessmentResponse
from app.services.handwriting_service import assess_handwriting

router = APIRouter(tags=["handwriting"])


@router.post("/assess/handwriting", response_model=HandwritingAssessmentResponse)
async def assess_handwriting_endpoint(file: UploadFile) -> HandwritingAssessmentResponse:
    """Runs the handwriting CNN on an uploaded image and returns a risk assessment.

    The image is processed entirely in memory and is not written to disk or
    persisted anywhere by default (see Settings.retain_uploads).
    """
    settings = get_settings()

    if not file.content_type or not file.content_type.startswith("image/"):
        raise InvalidImageError(f"Expected an image file, got content-type '{file.content_type}'")

    image_bytes = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(image_bytes) > max_bytes:
        raise InvalidImageError(f"Image exceeds the {settings.max_upload_size_mb}MB upload limit")
    if not image_bytes:
        raise InvalidImageError("Uploaded file is empty")

    return assess_handwriting(image_bytes)
