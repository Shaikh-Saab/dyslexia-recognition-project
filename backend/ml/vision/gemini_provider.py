import logging
import time

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError

from ml.vision.base import (
    VisionProvider,
    VisionProviderInvalidOutput,
    VisionProviderRateLimited,
    VisionProviderRefused,
    VisionProviderTimeout,
    VisionProviderUnavailable,
)
from ml.vision.prompt import HANDWRITING_ASSESSMENT_PROMPT
from ml.vision.schemas import LLMVisionAssessment, ModelGeneratedAssessment

logger = logging.getLogger(__name__)

# finish_reason values that mean the provider declined to answer (safety/policy),
# as opposed to merely producing an unusable response.
_REFUSAL_FINISH_REASONS = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}


class GeminiProvider(VisionProvider):
    provider_name = "gemini"

    def __init__(
        self, api_key: str, model_name: str, temperature: float, timeout_seconds: int = 30,
        prompt_text: str = HANDWRITING_ASSESSMENT_PROMPT, prompt_variant_name: str = "A_baseline",
    ) -> None:
        self._model_name = model_name
        self._temperature = temperature
        self._prompt_text = prompt_text
        self.prompt_variant_name = prompt_variant_name
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_seconds * 1000),  # SDK timeout is in milliseconds
        )

    def assess_image(self, image_bytes: bytes, mime_type: str) -> LLMVisionAssessment:
        contents = [
            self._prompt_text,
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
        ]
        config = types.GenerateContentConfig(
            temperature=self._temperature,
            response_mime_type="application/json",
            response_schema=ModelGeneratedAssessment,
        )

        started = time.perf_counter()
        try:
            response = self._client.models.generate_content(model=self._model_name, contents=contents, config=config)
        except genai_errors.ClientError as exc:
            if exc.code == 429:
                raise VisionProviderRateLimited(str(exc)) from exc
            if exc.code in (401, 403):
                raise VisionProviderUnavailable("Gemini rejected the request credentials.") from exc
            if exc.code in (408, 504):
                raise VisionProviderTimeout(str(exc)) from exc
            raise VisionProviderUnavailable(str(exc)) from exc
        except genai_errors.ServerError as exc:
            raise VisionProviderUnavailable(str(exc)) from exc
        except TimeoutError as exc:
            raise VisionProviderTimeout(str(exc)) from exc
        except Exception as exc:  # network errors, SDK-internal errors, etc.
            raise VisionProviderUnavailable(str(exc)) from exc
        latency = time.perf_counter() - started

        finish_reason = self._finish_reason(response)
        if finish_reason in _REFUSAL_FINISH_REASONS:
            raise VisionProviderRefused(f"Gemini declined to produce a response (finish_reason={finish_reason}).")

        parsed = getattr(response, "parsed", None)
        if parsed is None:
            raise VisionProviderInvalidOutput(
                f"Gemini response did not contain a parseable structured result (finish_reason={finish_reason})."
            )

        try:
            if isinstance(parsed, ModelGeneratedAssessment):
                model_fields = parsed.model_dump()
            else:
                model_fields = ModelGeneratedAssessment.model_validate(parsed).model_dump()
            assessment = LLMVisionAssessment(
                **model_fields,
                provider=self.provider_name,
                model_name=self._model_name,
            )
        except ValidationError as exc:
            raise VisionProviderInvalidOutput(f"Gemini response failed schema validation: {exc}") from exc

        logger.info(
            "gemini vision assessment complete: risk_level=%s confidence=%s latency=%.2fs",
            assessment.risk_level.value, assessment.confidence.value, latency,
        )
        return assessment

    @staticmethod
    def _finish_reason(response: types.GenerateContentResponse) -> str | None:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return None
        reason = getattr(candidates[0], "finish_reason", None)
        return reason.value if reason is not None else None
