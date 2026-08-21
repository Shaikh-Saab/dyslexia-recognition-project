"""Shared pytest fixtures.

This is the first conftest.py in the repo. The codebase has no Depends()-based
dependency injection anywhere -- model/provider singletons are plain
lru_cache-memoized module-level factory functions (e.g.
ml.cnn.inference.get_cnn_model, app.services.vision_llm_service.get_vision_provider).
The established pattern for injecting a fake in tests is therefore to
monkeypatch the factory function itself (Python resolves that name at call
time, not import time, so this requires no production-code changes and no
lru_cache manipulation). Future features needing mocked externals should
follow the same pattern.
"""

import pytest

from ml.vision.base import VisionProvider
from ml.vision.schemas import LLMVisionAssessment


class FakeVisionProvider(VisionProvider):
    provider_name = "fake"

    def __init__(self, result: LLMVisionAssessment | None = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[tuple[bytes, str]] = []

    def assess_image(self, image_bytes: bytes, mime_type: str) -> LLMVisionAssessment:
        self.calls.append((image_bytes, mime_type))
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result


@pytest.fixture
def fake_vision_provider(monkeypatch):
    """Patches app.services.vision_llm_service.get_vision_provider so no test
    ever makes a real network call, regardless of whether a real
    GEMINI_API_KEY happens to be set in the environment. Configure the
    returned FakeVisionProvider's .result or .error before invoking the
    endpoint/service under test."""
    provider = FakeVisionProvider()
    monkeypatch.setattr(
        "app.services.vision_llm_service.get_vision_provider",
        lambda: provider,
    )
    return provider


@pytest.fixture
def fake_unified_vision_provider(monkeypatch):
    """Same pattern as fake_vision_provider, but for the Phase 8
    provider-agnostic POST /assess/vision path -- patches
    app.services.vision_assessment_service.get_unified_vision_provider."""
    provider = FakeVisionProvider()
    monkeypatch.setattr(
        "app.services.vision_assessment_service.get_unified_vision_provider",
        lambda: provider,
    )
    return provider
