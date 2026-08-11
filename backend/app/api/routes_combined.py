from fastapi import APIRouter, Form, UploadFile

from app.config import get_settings
from app.core.exceptions import InvalidImageError, InvalidTextError
from app.schemas.combined import CombinedAssessmentResponse
from app.services.fusion_service import assess_combined

router = APIRouter(tags=["combined"])


@router.post("/assess/combined", response_model=CombinedAssessmentResponse)
async def assess_combined_endpoint(
    file: UploadFile | None = None,
    text: str | None = Form(None),
) -> CombinedAssessmentResponse:
    """Runs both the CNN and NLP pipelines (whichever inputs are provided) and fuses the results.

    At least one of `file` (handwriting image) or `text` (writing sample) must be provided.
    """
    settings = get_settings()

    image_bytes: bytes | None = None
    if file is not None and file.filename:
        if not file.content_type or not file.content_type.startswith("image/"):
            raise InvalidImageError(f"Expected an image file, got content-type '{file.content_type}'")
        image_bytes = await file.read()
        max_bytes = settings.max_upload_size_mb * 1024 * 1024
        if len(image_bytes) > max_bytes:
            raise InvalidImageError(f"Image exceeds the {settings.max_upload_size_mb}MB upload limit")

    clean_text = text.strip() if text else None
    if text is not None and not clean_text:
        raise InvalidTextError("text must not be blank if provided")

    if image_bytes is None and clean_text is None:
        raise InvalidTextError("At least one of an image file or a text sample must be provided")

    return assess_combined(image_bytes, clean_text)
