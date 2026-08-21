from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors

from app.core.exceptions import VisionConfigError
from app.services import vision_llm_service
from ml.vision.base import (
    VisionProviderConfigError,
    VisionProviderInvalidOutput,
    VisionProviderRateLimited,
    VisionProviderRefused,
    VisionProviderTimeout,
    VisionProviderUnavailable,
)
from ml.vision.gemini_provider import GeminiProvider
from ml.vision.prompt import HANDWRITING_ASSESSMENT_PROMPT
from ml.vision.schemas import ImageQuality, LLMConfidence, LLMRiskLevel, ModelGeneratedAssessment


class _FakeModels:
    def __init__(self, response=None, exc=None):
        self._response = response
        self._exc = exc
        self.last_contents = None

    def generate_content(self, *, model, contents, config):
        self.last_contents = contents
        if self._exc is not None:
            raise self._exc
        return self._response


class _FakeClient:
    def __init__(self, response=None, exc=None, **kwargs):
        self.models = _FakeModels(response, exc)


def _fake_response(parsed=None, finish_reason="STOP"):
    candidate = SimpleNamespace(finish_reason=SimpleNamespace(value=finish_reason) if finish_reason else None)
    return SimpleNamespace(parsed=parsed, candidates=[candidate])


def _make_provider(monkeypatch, response=None, exc=None) -> GeminiProvider:
    monkeypatch.setattr(
        "ml.vision.gemini_provider.genai.Client",
        lambda **kwargs: _FakeClient(response=response, exc=exc),
    )
    return GeminiProvider(api_key="test-key", model_name="gemini-2.5-flash", temperature=0.1)


def _make_provider_and_client(monkeypatch, response=None, exc=None, **provider_kwargs) -> tuple[GeminiProvider, _FakeClient]:
    fake_client = _FakeClient(response=response, exc=exc)
    monkeypatch.setattr("ml.vision.gemini_provider.genai.Client", lambda **kwargs: fake_client)
    provider = GeminiProvider(api_key="test-key", model_name="gemini-2.5-flash", temperature=0.1, **provider_kwargs)
    return provider, fake_client


def _valid_model_output() -> ModelGeneratedAssessment:
    return ModelGeneratedAssessment(
        risk_level=LLMRiskLevel.LOW,
        confidence=LLMConfidence.HIGH,
        risk_score=0.1,
        observations=["Consistent letter sizing."],
        possible_indicators=[],
        image_quality=ImageQuality(adequate=True, issues=[]),
        limitations=[],
    )


# -- get_vision_provider() config handling --------------------------------

def test_missing_api_key_raises_config_error(monkeypatch):
    monkeypatch.setattr(
        vision_llm_service, "get_settings",
        lambda: SimpleNamespace(vision_provider="gemini", gemini_api_key="", vision_model="x", vision_temperature=0.1, vision_request_timeout_seconds=30),
    )
    vision_llm_service.get_vision_provider.cache_clear()
    with pytest.raises(VisionProviderConfigError):
        vision_llm_service.get_vision_provider()
    vision_llm_service.get_vision_provider.cache_clear()


def test_run_llm_assessment_maps_config_error_without_leaking_details(monkeypatch):
    monkeypatch.setattr(
        vision_llm_service, "get_vision_provider",
        lambda: (_ for _ in ()).throw(VisionProviderConfigError("GEMINI_API_KEY is not configured.")),
    )
    with pytest.raises(VisionConfigError) as excinfo:
        vision_llm_service.run_llm_assessment(b"bytes", "image/png")
    assert "GEMINI_API_KEY" not in str(excinfo.value.message)


# -- GeminiProvider error/output mapping -----------------------------------

def test_successful_response_is_validated_and_server_fields_set(monkeypatch):
    provider = _make_provider(monkeypatch, response=_fake_response(parsed=_valid_model_output()))
    assessment = provider.assess_image(b"bytes", "image/png")
    assert assessment.provider == "gemini"
    assert assessment.model_name == "gemini-2.5-flash"
    assert assessment.risk_level == LLMRiskLevel.LOW


def test_provider_and_model_name_cannot_be_smuggled_by_the_model(monkeypatch):
    # Even if something upstream tried to inject different provider/model_name
    # values, GeminiProvider always sets them itself from its own config --
    # ModelGeneratedAssessment (what's actually requested from the model) has
    # no provider/model_name fields at all, so there's nothing to smuggle.
    assert "provider" not in ModelGeneratedAssessment.model_fields
    assert "model_name" not in ModelGeneratedAssessment.model_fields
    provider = _make_provider(monkeypatch, response=_fake_response(parsed=_valid_model_output()))
    assessment = provider.assess_image(b"bytes", "image/png")
    assert assessment.provider == provider.provider_name


def test_default_prompt_is_baseline_a(monkeypatch):
    # /assess/handwriting-llm's factory (vision_llm_service.get_vision_provider)
    # never passes prompt_text/prompt_variant_name -- these defaults are what
    # keeps that endpoint's behavior byte-for-byte unchanged.
    provider, client = _make_provider_and_client(monkeypatch, response=_fake_response(parsed=_valid_model_output()))
    provider.assess_image(b"bytes", "image/png")
    assert client.models.last_contents[0] == HANDWRITING_ASSESSMENT_PROMPT
    assert provider.prompt_variant_name == "A_baseline"


def test_custom_prompt_override_is_actually_sent(monkeypatch):
    custom_prompt = "a different system prompt, for test purposes only"
    provider, client = _make_provider_and_client(
        monkeypatch, response=_fake_response(parsed=_valid_model_output()),
        prompt_text=custom_prompt, prompt_variant_name="B_structured",
    )
    provider.assess_image(b"bytes", "image/png")
    assert client.models.last_contents[0] == custom_prompt
    assert provider.prompt_variant_name == "B_structured"


def test_none_parsed_response_raises_invalid_output(monkeypatch):
    provider = _make_provider(monkeypatch, response=_fake_response(parsed=None))
    with pytest.raises(VisionProviderInvalidOutput):
        provider.assess_image(b"bytes", "image/png")


def test_safety_finish_reason_raises_refused(monkeypatch):
    provider = _make_provider(monkeypatch, response=_fake_response(parsed=None, finish_reason="SAFETY"))
    with pytest.raises(VisionProviderRefused):
        provider.assess_image(b"bytes", "image/png")


def test_rate_limit_client_error_mapped(monkeypatch):
    exc = genai_errors.ClientError(code=429, response_json={"error": {"message": "quota exceeded"}})
    provider = _make_provider(monkeypatch, exc=exc)
    with pytest.raises(VisionProviderRateLimited):
        provider.assess_image(b"bytes", "image/png")


def test_timeout_client_error_mapped(monkeypatch):
    exc = genai_errors.ClientError(code=504, response_json={"error": {"message": "deadline exceeded"}})
    provider = _make_provider(monkeypatch, exc=exc)
    with pytest.raises(VisionProviderTimeout):
        provider.assess_image(b"bytes", "image/png")


def test_server_error_mapped_to_unavailable(monkeypatch):
    exc = genai_errors.ServerError(code=503, response_json={"error": {"message": "backend unavailable"}})
    provider = _make_provider(monkeypatch, exc=exc)
    with pytest.raises(VisionProviderUnavailable):
        provider.assess_image(b"bytes", "image/png")


def test_malformed_parsed_payload_raises_invalid_output(monkeypatch):
    # parsed is present but not a valid ModelGeneratedAssessment shape.
    provider = _make_provider(monkeypatch, response=_fake_response(parsed={"risk_level": "not_a_real_level"}))
    with pytest.raises(VisionProviderInvalidOutput):
        provider.assess_image(b"bytes", "image/png")
