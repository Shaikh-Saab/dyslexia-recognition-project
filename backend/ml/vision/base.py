from abc import ABC, abstractmethod

from ml.vision.schemas import LLMVisionAssessment


class VisionProviderError(Exception):
    """Base class for all vision-provider failures. Framework-agnostic -- never
    raises/depends on FastAPI so ml/ stays importable from plain scripts
    (e.g. the phase7 evaluation script) with no app/ on the path."""


class VisionProviderConfigError(VisionProviderError):
    """Provider is not configured (missing/unsupported API key or provider name)."""


class VisionProviderTimeout(VisionProviderError):
    """The provider did not respond within the configured timeout."""


class VisionProviderRateLimited(VisionProviderError):
    """The provider rejected the request due to rate limiting/quota."""


class VisionProviderInvalidOutput(VisionProviderError):
    """The provider returned a response that could not be validated against
    the expected structured-output schema (malformed/empty/truncated)."""


class VisionProviderRefused(VisionProviderError):
    """The provider declined to produce a response (safety block, blocklist,
    prohibited content, etc.)."""


class VisionProviderUnavailable(VisionProviderError):
    """Generic/network failure, or any provider error that doesn't fit a more
    specific category above."""


class VisionProvider(ABC):
    """Abstract multimodal vision provider. Implementations must never be
    told the dataset label of an image -- assess_image takes only the raw
    image bytes and its MIME type, nothing else, so label leakage is
    structurally impossible rather than merely a convention to remember."""

    provider_name: str

    @abstractmethod
    def assess_image(self, image_bytes: bytes, mime_type: str) -> LLMVisionAssessment:
        raise NotImplementedError
