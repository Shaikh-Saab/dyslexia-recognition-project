from functools import lru_cache

from app.config import get_settings
from app.services._vision_error_mapping import translate_vision_provider_error
from app.services.handwriting_service import resolve_checkpoint_path
from ml.analysis.phase8_followup_prompts import PROMPT_B_STRUCTURED
from ml.vision.base import VisionProvider, VisionProviderConfigError
from ml.vision.cnn_provider import CnnVisionProvider
from ml.vision.gemini_provider import GeminiProvider
from ml.vision.schemas import LLMVisionAssessment
from ml.vision.service import assess_image


@lru_cache
def get_unified_vision_provider() -> VisionProvider:
    """Provider-agnostic factory backing POST /assess/vision. Mirrors the
    lru_cache-singleton-factory pattern used everywhere else in this codebase
    (ml.cnn.inference.get_cnn_model, vision_llm_service.get_vision_provider).
    Tests monkeypatch this function directly, same DI pattern as the rest of
    the vision pathway (see backend/tests/conftest.py).

    The "gemini" branch deliberately builds its own GeminiProvider rather
    than delegating to vision_llm_service.get_vision_provider() (which backs
    the separate /assess/handwriting-llm endpoint and is hardcoded to Prompt
    A): this path uses the frozen Prompt B configuration, per the
    deployment-domain evaluation (results/deployment_domain_evaluation/) that
    showed it -- unlike the CNN -- does not collapse into a near-constant-
    positive classifier on realistic external photographs. PROMPT_B_STRUCTURED
    is imported, never redefined, from its frozen home in
    ml/analysis/phase8_followup_prompts.py."""
    settings = get_settings()
    provider_name = settings.unified_vision_provider
    if provider_name == "cnn":
        return CnnVisionProvider(checkpoint_path=resolve_checkpoint_path())
    if provider_name == "gemini":
        if not settings.gemini_api_key:
            raise VisionProviderConfigError("GEMINI_API_KEY is not configured.")
        return GeminiProvider(
            api_key=settings.gemini_api_key, model_name=settings.vision_model,
            temperature=settings.vision_temperature, timeout_seconds=settings.vision_request_timeout_seconds,
            prompt_text=PROMPT_B_STRUCTURED, prompt_variant_name="B_structured",
        )
    raise VisionProviderConfigError(f"Unsupported unified_vision_provider '{provider_name}'.")


def run_unified_vision_assessment(image_bytes: bytes, mime_type: str) -> LLMVisionAssessment:
    try:
        provider = get_unified_vision_provider()
        return assess_image(provider, image_bytes, mime_type)
    except Exception as exc:
        raise translate_vision_provider_error(exc) from exc
