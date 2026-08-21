"""Shared VisionProvider-exception -> AssessmentError translation, used by
both app.services.vision_assessment_service (Phase 8, provider-agnostic) and
duplicated (not imported) by app.services.vision_llm_service (Phase 7) so
that file stays byte-for-byte untouched. Kept as its own tiny module rather
than edited into vision_llm_service.py directly."""

import logging

from app.core.exceptions import (
    VisionConfigError,
    VisionInvalidResponseError,
    VisionProviderUnavailableError,
    VisionRateLimitedError,
    VisionTimeoutError,
)
from ml.vision.base import (
    VisionProviderConfigError,
    VisionProviderInvalidOutput,
    VisionProviderRateLimited,
    VisionProviderRefused,
    VisionProviderTimeout,
    VisionProviderUnavailable,
)

logger = logging.getLogger(__name__)


def translate_vision_provider_error(exc: Exception) -> Exception:
    """Maps a raw ml.vision.base exception (or any unexpected exception) to
    the appropriate app.core.exceptions.AssessmentError subclass. Never
    leaks provider internals/stack traces into the returned exception's
    message -- callers should log the original exception separately if
    detail is needed server-side."""
    if isinstance(exc, VisionProviderConfigError):
        return VisionConfigError("The vision assessment service is not configured.")
    if isinstance(exc, VisionProviderTimeout):
        return VisionTimeoutError("The vision assessment service timed out.")
    if isinstance(exc, VisionProviderRateLimited):
        return VisionRateLimitedError("The vision assessment service is rate-limited. Try again shortly.")
    if isinstance(exc, VisionProviderInvalidOutput):
        return VisionInvalidResponseError("The vision assessment service returned an unusable response.")
    if isinstance(exc, (VisionProviderRefused, VisionProviderUnavailable)):
        logger.exception("Vision provider call failed.")
        return VisionProviderUnavailableError("The vision assessment service is temporarily unavailable.")
    logger.exception("Unexpected error calling the vision provider.")
    return VisionProviderUnavailableError("The vision assessment service is temporarily unavailable.")
