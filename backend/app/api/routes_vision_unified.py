from fastapi import APIRouter, UploadFile

from app.config import get_settings
from app.core.exceptions import InvalidImageError
from app.schemas.vision import LLMVisionAssessment
from app.services.vision_assessment_service import run_unified_vision_assessment

router = APIRouter(tags=["vision"])


@router.post("/assess/vision", response_model=LLMVisionAssessment)
async def assess_vision_endpoint(file: UploadFile) -> LLMVisionAssessment:
    """Phase 8 scaffold: provider-configurable handwriting assessment, routed
    via Settings.unified_vision_provider ("cnn" or "gemini"; defaults to
    "cnn" so out-of-the-box behavior is unchanged). Additive and separate
    from /assess/handwriting (production CNN) and /assess/handwriting-llm
    (Phase 7 experimental Gemini) -- neither of those endpoints is touched
    by this one's existence.

    The image is processed entirely in memory and is not written to disk.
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

    return run_unified_vision_assessment(image_bytes, mime_type=file.content_type)
