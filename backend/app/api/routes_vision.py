from fastapi import APIRouter, UploadFile

from app.config import get_settings
from app.core.exceptions import InvalidImageError
from app.schemas.vision import LLMVisionAssessment
from app.services.vision_llm_service import run_llm_assessment

router = APIRouter(tags=["vision"])


@router.post("/assess/handwriting-llm", response_model=LLMVisionAssessment)
async def assess_handwriting_llm_endpoint(file: UploadFile) -> LLMVisionAssessment:
    """Experimental: sends the uploaded image to a pretrained multimodal LLM
    (see backend/ml/vision/) instead of the production CNN. Additive-only --
    /assess/handwriting is untouched and remains the default pathway.

    The image is processed entirely in memory and is not written to disk.
    Unlike the local CNN pathway, this experimental pathway sends the image
    to an external AI provider (see Settings.vision_provider).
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

    return run_llm_assessment(image_bytes, mime_type=file.content_type)
