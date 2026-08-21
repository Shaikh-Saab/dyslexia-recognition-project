"""Phase 8 follow-up: prompt variants for the ablation experiment, plus a
self-contained Gemini-calling provider that accepts a configurable prompt.

PROMPT_A is imported, never redefined, from the historical Phase 7/8 prompt --
guaranteeing the control condition is byte-identical to what's already
deployed. ml/vision/prompt.py itself is not modified.

PromptableGeminiProvider intentionally DUPLICATES (does not import/subclass)
ml.vision.gemini_provider.GeminiProvider's request/response logic, because
that file hardcodes HANDWRITING_ASSESSMENT_PROMPT inline with no clean
override seam. Duplicating ~30 lines here keeps gemini_provider.py --
genuine Phase 7/8 production infrastructure -- completely untouched. Because
this class implements the same VisionProvider interface, it flows through
the unmodified ml.vision.service.assess_image(provider, image_bytes,
mime_type) call unchanged, which is what gives it the same structural
label-leakage guarantee Phase 7/8 already established: there is no
parameter through which a label could reach the prompt.
"""

import logging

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
from ml.vision.prompt import HANDWRITING_ASSESSMENT_PROMPT as PROMPT_A_BASELINE
from ml.vision.schemas import LLMVisionAssessment, ModelGeneratedAssessment

logger = logging.getLogger(__name__)

_REFUSAL_FINISH_REASONS = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}


PROMPT_B_STRUCTURED = """\
You are a multimodal handwriting-analysis assistant supporting an undergraduate research prototype called \
an Early Risk Assessment System for Learning Disabilities.

This system is NOT a medical diagnostic tool.

Analyze ONLY the visible handwriting in the provided image.

The purpose is to identify visible handwriting characteristics that MAY be associated with potential \
indicators of dysgraphia. These characteristics are not diagnostic and can occur in people without \
dysgraphia.

Do not diagnose dysgraphia. Do not say that the writer has dysgraphia. Do not infer medical conditions, \
neurological conditions, age, gender, ethnicity, intelligence, personality, or other personal attributes.

First determine whether the image contains enough clearly visible handwritten material for a meaningful \
preliminary screening assessment.

IMPORTANT: separately consider two different categories of what you observe:

HANDWRITING CHARACTERISTICS (the actual subject of this assessment):
- letter formation consistency
- spacing between letters and words
- alignment to baseline
- letter/word size consistency
- irregularity of letter forms
- line stability across the sample
- apparent writing effort, where visually observable from the strokes themselves
- overall legibility
- consistency across multiple lines or the full sample

IMAGE / PRESENTATION ARTIFACTS (NOT evidence of dysgraphia):
- blur, out-of-focus regions
- camera rotation or the photo being tilted
- shadows, glare, or uneven lighting
- perspective distortion
- background clutter or objects visible around the paper
- paper color, ink color, or photographic style

Do NOT treat any image/presentation artifact as evidence of a handwriting characteristic. A blurry, rotated, \
or cluttered photo of clear handwriting is still clear handwriting -- do not let the photo's presentation \
lower your assessment of the writing itself. Do NOT treat any individual handwriting characteristic as proof \
of dysgraphia, and do NOT assume that messy handwriting alone means dysgraphia.

If the image quality or handwriting quantity is insufficient to see the actual letterforms, return \
"insufficient_evidence" rather than guessing.

Return a structured assessment containing: (1) preliminary risk level, (2) confidence, (3) a 0-1 preliminary \
risk score, (4) observable handwriting characteristics (not image artifacts), (5) possible indicators, (6) \
image-quality assessment, (7) limitations.

The final assessment must remain explicitly preliminary and non-diagnostic.
"""

PROMPT_C_STRUCTURED_QUALITY_AWARE = """\
You are a multimodal handwriting-analysis assistant supporting an undergraduate research prototype called \
an Early Risk Assessment System for Learning Disabilities.

This system is NOT a medical diagnostic tool.

Analyze ONLY the visible handwriting in the provided image.

The purpose is to identify visible handwriting characteristics that MAY be associated with potential \
indicators of dysgraphia. These characteristics are not diagnostic and can occur in people without \
dysgraphia.

Do not diagnose dysgraphia. Do not say that the writer has dysgraphia. Do not infer medical conditions, \
neurological conditions, age, gender, ethnicity, intelligence, personality, or other personal attributes.

STEP 1 -- Assess image quality FIRST, before assessing the handwriting itself. Explicitly and mentally \
account for: blur or out-of-focus regions, rotation or tilt of the photo, perspective distortion, uneven \
lighting or shadows, glare or reflections, and background clutter. These are properties of the PHOTOGRAPH, \
not of the handwriting.

STEP 2 -- Do NOT interpret any of the above image artifacts as handwriting abnormalities. For example: if a \
line looks wavy only because the photo is tilted, that is not baseline instability. If letters look \
blurred/soft only because the camera was out of focus, that is not irregular letter formation. Mentally \
correct for these artifacts before judging the handwriting.

STEP 3 -- Base your final assessment ONLY on handwriting characteristics that remain observable and \
attributable to the writing itself AFTER accounting for presentation artifacts: letter formation \
consistency, spacing, alignment to baseline, letter/word size consistency, irregularity of forms, line \
stability, apparent writing effort, overall legibility, and consistency across the sample.

STEP 4 -- If, after accounting for image quality, the image genuinely does not contain enough usable \
handwriting evidence to assess these characteristics, return "insufficient_evidence" rather than inventing \
an assessment. Do not let a difficult photo alone push you toward insufficient_evidence either -- only use \
it when the handwriting itself, once artifacts are mentally corrected for, still cannot be meaningfully \
assessed.

Do NOT treat any individual handwriting characteristic as proof of dysgraphia, and do NOT assume that messy \
handwriting alone means dysgraphia. Do NOT use ink color, paper color, or photographic style as evidence.

Return a structured assessment containing: (1) preliminary risk level, (2) confidence, (3) a 0-1 preliminary \
risk score, (4) observable handwriting characteristics, (5) possible indicators, (6) image-quality \
assessment (this should reflect what you found in STEP 1), (7) limitations.

The final assessment must remain explicitly preliminary and non-diagnostic.
"""

PROMPTS = {
    "A_baseline": PROMPT_A_BASELINE,
    "B_structured": PROMPT_B_STRUCTURED,
    "C_structured_quality_aware": PROMPT_C_STRUCTURED_QUALITY_AWARE,
}


class PromptableGeminiProvider(VisionProvider):
    provider_name = "gemini"

    def __init__(self, api_key: str, model_name: str, temperature: float, prompt_text: str, prompt_variant_name: str, timeout_seconds: int = 45) -> None:
        self._model_name = model_name
        self._temperature = temperature
        self._prompt_text = prompt_text
        self.prompt_variant_name = prompt_variant_name
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_seconds * 1000))

    def assess_image(self, image_bytes: bytes, mime_type: str) -> LLMVisionAssessment:
        contents = [self._prompt_text, types.Part.from_bytes(data=image_bytes, mime_type=mime_type)]
        config = types.GenerateContentConfig(
            temperature=self._temperature,
            response_mime_type="application/json",
            response_schema=ModelGeneratedAssessment,
        )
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
        except Exception as exc:
            raise VisionProviderUnavailable(str(exc)) from exc

        finish_reason = self._finish_reason(response)
        if finish_reason in _REFUSAL_FINISH_REASONS:
            raise VisionProviderRefused(f"Gemini declined to produce a response (finish_reason={finish_reason}).")

        parsed = getattr(response, "parsed", None)
        if parsed is None:
            raise VisionProviderInvalidOutput(f"Gemini response did not contain a parseable structured result (finish_reason={finish_reason}).")

        try:
            model_fields = parsed.model_dump() if isinstance(parsed, ModelGeneratedAssessment) else ModelGeneratedAssessment.model_validate(parsed).model_dump()
            assessment = LLMVisionAssessment(**model_fields, provider=self.provider_name, model_name=self._model_name)
        except ValidationError as exc:
            raise VisionProviderInvalidOutput(f"Gemini response failed schema validation: {exc}") from exc

        return assessment

    @staticmethod
    def _finish_reason(response) -> str | None:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return None
        reason = getattr(candidates[0], "finish_reason", None)
        return reason.value if reason is not None else None
