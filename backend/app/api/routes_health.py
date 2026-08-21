from fastapi import APIRouter, Request

from app.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> dict:
    """Liveness/readiness check, reports whether the CNN and NLP models loaded at startup.

    vision_provider_configured is a presence check only (no key content, no
    API call) -- the optional experimental LLM pathway being unconfigured
    never makes this endpoint unhealthy.
    """
    return {
        "status": "ok",
        "models_loaded": getattr(request.app.state, "models_loaded", False),
        "models_load_error": getattr(request.app.state, "models_load_error", None),
        "vision_provider_configured": bool(get_settings().gemini_api_key),
    }


@router.get("/")
def root() -> dict:
    return {"message": "Early Risk Assessment System API. See /docs for the full API reference."}
