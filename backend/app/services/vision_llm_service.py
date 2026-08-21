import logging
from functools import lru_cache

from app.config import get_settings
from app.core.exceptions import (
    VisionConfigError,
    VisionInvalidResponseError,
    VisionProviderUnavailableError,
    VisionRateLimitedError,
    VisionTimeoutError,
)
from ml.vision.base import (
    VisionProvider,
    VisionProviderConfigError,
    VisionProviderInvalidOutput,
    VisionProviderRateLimited,
    VisionProviderRefused,
    VisionProviderTimeout,
    VisionProviderUnavailable,
)
from ml.vision.gemini_provider import GeminiProvider
from ml.vision.schemas import LLMVisionAssessment
from ml.vision.service import assess_image

logger = logging.getLogger(__name__)


@lru_cache
def get_vision_provider() -> VisionProvider:
    """Builds (once, cached) the configured vision provider. Mirrors
    ml.cnn.inference.get_cnn_model's singleton-factory pattern. Tests
    monkeypatch this function directly (see backend/tests/conftest.py) to
    inject a fake provider -- the only DI seam in this no-Depends() codebase."""
    settings = get_settings()
    if settings.vision_provider != "gemini":
        raise VisionProviderConfigError(f"Unsupported VISION_PROVIDER '{settings.vision_provider}'.")
    if not settings.gemini_api_key:
        raise VisionProviderConfigError("GEMINI_API_KEY is not configured.")
    return GeminiProvider(
        api_key=settings.gemini_api_key,
        model_name=settings.vision_model,
        temperature=settings.vision_temperature,
        timeout_seconds=settings.vision_request_timeout_seconds,
    )


def run_llm_assessment(image_bytes: bytes, mime_type: str) -> LLMVisionAssessment:
    try:
        provider = get_vision_provider()
        return assess_image(provider, image_bytes, mime_type)
    except VisionProviderConfigError as exc:
        # Never states whether a key is present/invalid -- just that the
        # experimental feature isn't available right now.
        raise VisionConfigError("The LLM handwriting assessment service is not configured.") from exc
    except VisionProviderTimeout as exc:
        raise VisionTimeoutError("The LLM handwriting assessment service timed out.") from exc
    except VisionProviderRateLimited as exc:
        raise VisionRateLimitedError("The LLM handwriting assessment service is rate-limited. Try again shortly.") from exc
    except VisionProviderInvalidOutput as exc:
        raise VisionInvalidResponseError("The LLM handwriting assessment service returned an unusable response.") from exc
    except (VisionProviderRefused, VisionProviderUnavailable) as exc:
        logger.exception("Vision provider call failed.")
        raise VisionProviderUnavailableError("The handwriting assessment service is temporarily unavailable.") from exc
    except Exception as exc:
        logger.exception("Unexpected error calling the vision provider.")
        raise VisionProviderUnavailableError("The handwriting assessment service is temporarily unavailable.") from exc
