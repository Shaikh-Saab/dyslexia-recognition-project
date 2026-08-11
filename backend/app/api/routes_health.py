from fastapi import APIRouter, Request

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> dict:
    """Liveness/readiness check, reports whether the CNN and NLP models loaded at startup."""
    return {
        "status": "ok",
        "models_loaded": getattr(request.app.state, "models_loaded", False),
    }


@router.get("/")
def root() -> dict:
    return {"message": "Early Risk Assessment System API. See /docs for the full API reference."}
