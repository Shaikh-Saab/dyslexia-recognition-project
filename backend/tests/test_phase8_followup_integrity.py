"""Structural label-leakage guarantee for the Phase 8 follow-up, mirroring
Phase 8's own test_assess_image_signature_has_no_label_parameter.

PromptableGeminiProvider still flows through the unmodified
ml.vision.service.assess_image(provider, image_bytes, mime_type) call --
this test proves that call shape still has no parameter through which a
dataset label could reach the prompt or the API request, and that
PromptableGeminiProvider itself satisfies the same VisionProvider interface
(no extra label-shaped constructor/call parameters)."""

import inspect

from ml.analysis.phase8_followup_prompts import PROMPTS, PromptableGeminiProvider
from ml.vision.base import VisionProvider


def test_assess_image_signature_has_no_label_parameter():
    from ml.vision.service import assess_image

    params = list(inspect.signature(assess_image).parameters)
    assert params == ["provider", "image_bytes", "mime_type"]


def test_promptable_gemini_provider_assess_image_signature_has_no_label_parameter():
    params = list(inspect.signature(PromptableGeminiProvider.assess_image).parameters)
    assert params == ["self", "image_bytes", "mime_type"]


def test_promptable_gemini_provider_implements_vision_provider_interface():
    assert issubclass(PromptableGeminiProvider, VisionProvider)


def test_three_prompt_variants_are_prespecified():
    assert set(PROMPTS.keys()) == {"A_baseline", "B_structured", "C_structured_quality_aware"}


def test_prompt_a_is_the_unmodified_historical_baseline():
    from ml.vision.prompt import HANDWRITING_ASSESSMENT_PROMPT

    assert PROMPTS["A_baseline"] is HANDWRITING_ASSESSMENT_PROMPT
