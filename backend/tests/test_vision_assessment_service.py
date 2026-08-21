from types import SimpleNamespace

import pytest

from app.core.exceptions import (
    VisionConfigError,
    VisionInvalidResponseError,
    VisionProviderUnavailableError,
    VisionRateLimitedError,
    VisionTimeoutError,
)
from app.services import vision_assessment_service
from ml.analysis.phase8_followup_prompts import PROMPT_B_STRUCTURED
from ml.vision.base import (
    VisionProviderConfigError,
    VisionProviderInvalidOutput,
    VisionProviderRateLimited,
    VisionProviderRefused,
    VisionProviderTimeout,
    VisionProviderUnavailable,
)
from ml.vision.cnn_provider import CnnVisionProvider


def _settings(provider: str) -> SimpleNamespace:
    return SimpleNamespace(
        unified_vision_provider=provider, cnn_model_path="", gemini_api_key="x",
        vision_model="gemini-3.5-flash", vision_temperature=0.2, vision_request_timeout_seconds=45,
    )


def test_cnn_provider_selected_by_default(monkeypatch):
    monkeypatch.setattr(vision_assessment_service, "get_settings", lambda: _settings("cnn"))
    monkeypatch.setattr(vision_assessment_service, "resolve_checkpoint_path", lambda: None)
    vision_assessment_service.get_unified_vision_provider.cache_clear()
    provider = vision_assessment_service.get_unified_vision_provider()
    assert isinstance(provider, CnnVisionProvider)
    vision_assessment_service.get_unified_vision_provider.cache_clear()


def test_gemini_provider_configured_with_frozen_prompt_b(monkeypatch):
    captured = {}

    class _CapturingGeminiProvider:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(vision_assessment_service, "get_settings", lambda: _settings("gemini"))
    monkeypatch.setattr(vision_assessment_service, "GeminiProvider", _CapturingGeminiProvider)
    vision_assessment_service.get_unified_vision_provider.cache_clear()
    provider = vision_assessment_service.get_unified_vision_provider()
    vision_assessment_service.get_unified_vision_provider.cache_clear()

    assert isinstance(provider, _CapturingGeminiProvider)
    assert captured["prompt_text"] is PROMPT_B_STRUCTURED
    assert captured["prompt_variant_name"] == "B_structured"
    assert captured["api_key"] == "x"
    assert captured["model_name"] == "gemini-3.5-flash"
    assert captured["temperature"] == 0.2
    assert captured["timeout_seconds"] == 45


def test_gemini_provider_requires_api_key(monkeypatch):
    settings = _settings("gemini")
    settings.gemini_api_key = ""
    monkeypatch.setattr(vision_assessment_service, "get_settings", lambda: settings)
    vision_assessment_service.get_unified_vision_provider.cache_clear()
    with pytest.raises(VisionProviderConfigError):
        vision_assessment_service.get_unified_vision_provider()
    vision_assessment_service.get_unified_vision_provider.cache_clear()


def test_unsupported_provider_raises_config_error(monkeypatch):
    monkeypatch.setattr(vision_assessment_service, "get_settings", lambda: _settings("not_a_real_provider"))
    vision_assessment_service.get_unified_vision_provider.cache_clear()
    with pytest.raises(VisionProviderConfigError):
        vision_assessment_service.get_unified_vision_provider()
    vision_assessment_service.get_unified_vision_provider.cache_clear()


@pytest.mark.parametrize(
    "raised,expected",
    [
        (VisionProviderConfigError("x"), VisionConfigError),
        (VisionProviderTimeout("x"), VisionTimeoutError),
        (VisionProviderRateLimited("x"), VisionRateLimitedError),
        (VisionProviderInvalidOutput("x"), VisionInvalidResponseError),
        (VisionProviderRefused("x"), VisionProviderUnavailableError),
        (VisionProviderUnavailable("x"), VisionProviderUnavailableError),
        (RuntimeError("unexpected"), VisionProviderUnavailableError),
    ],
)
def test_run_unified_vision_assessment_maps_errors(monkeypatch, raised, expected):
    monkeypatch.setattr(
        vision_assessment_service, "get_unified_vision_provider",
        lambda: (_ for _ in ()).throw(raised),
    )
    with pytest.raises(expected):
        vision_assessment_service.run_unified_vision_assessment(b"bytes", "image/png")


def test_no_provider_internals_leak_in_mapped_error_message(monkeypatch):
    monkeypatch.setattr(
        vision_assessment_service, "get_unified_vision_provider",
        lambda: (_ for _ in ()).throw(RuntimeError("secret internal detail sk-12345")),
    )
    with pytest.raises(VisionProviderUnavailableError) as excinfo:
        vision_assessment_service.run_unified_vision_assessment(b"bytes", "image/png")
    assert "sk-12345" not in str(excinfo.value.message)
