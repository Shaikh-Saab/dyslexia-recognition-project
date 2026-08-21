from ml.vision.base import VisionProvider
from ml.vision.image_prep import normalize_image_orientation
from ml.vision.schemas import LLMVisionAssessment


def assess_image(provider: VisionProvider, image_bytes: bytes, mime_type: str) -> LLMVisionAssessment:
    """Thin, provider-agnostic entry point used by both the API layer
    (app/services/vision_llm_service.py, which owns settings/caching) and the
    phase7 evaluation script (which constructs its own provider instances).
    Intentionally takes no dataset label -- callers must not have one to pass.

    Applies EXIF orientation correction once, ahead of every provider, so a
    sideways phone photo is not misread by either the CNN or Gemini."""
    image_bytes, mime_type = normalize_image_orientation(image_bytes, mime_type)
    return provider.assess_image(image_bytes, mime_type)
