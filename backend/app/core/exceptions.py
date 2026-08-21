class AssessmentError(Exception):
    """Base class for all domain errors raised by the assessment pipeline."""

    status_code: int = 400
    error_code: str = "assessment_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidImageError(AssessmentError):
    status_code = 400
    error_code = "invalid_image"


class NoTextDetectedError(AssessmentError):
    status_code = 422
    error_code = "no_text_detected"


class InvalidTextError(AssessmentError):
    status_code = 400
    error_code = "invalid_text"


class ModelNotLoadedError(AssessmentError):
    status_code = 503
    error_code = "model_not_loaded"


class VisionConfigError(AssessmentError):
    status_code = 503
    error_code = "vision_provider_not_configured"


class VisionTimeoutError(AssessmentError):
    status_code = 504
    error_code = "vision_provider_timeout"


class VisionRateLimitedError(AssessmentError):
    status_code = 429
    error_code = "vision_provider_rate_limited"


class VisionInvalidResponseError(AssessmentError):
    status_code = 502
    error_code = "vision_invalid_response"


class VisionProviderUnavailableError(AssessmentError):
    status_code = 502
    error_code = "vision_provider_unavailable"
