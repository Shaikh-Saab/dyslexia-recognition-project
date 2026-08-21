import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import routes_combined, routes_handwriting, routes_health, routes_text, routes_vision, routes_vision_unified
from app.config import get_settings
from app.core.exceptions import AssessmentError
from app.logging_config import configure_logging
from app.services.handwriting_service import current_model_status, resolve_checkpoint_path
from ml.cnn.inference import get_cnn_model
from ml.nlp.model import get_nlp_model_and_tokenizer
from ml.ocr.detection import get_ocr_reader

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    logger.info("Loading models...")
    try:
        checkpoint_path = resolve_checkpoint_path()
        get_cnn_model(checkpoint_path)  # loads once here; reused (not retrained) for every request
        get_nlp_model_and_tokenizer()
        get_ocr_reader()  # warms the no-text-detected gate's OCR model too
        app.state.models_loaded = True
        app.state.models_load_error = None
        logger.info(
            "Models loaded successfully. CNN model_status=%s checkpoint=%s",
            current_model_status().value, checkpoint_path or "(none, untrained backbone)",
        )
    except Exception as exc:
        app.state.models_loaded = False
        app.state.models_load_error = str(exc)
        logger.exception("Failed to load one or more models at startup.")
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Early Risk Assessment System for Learning Disabilities",
        description=(
            "AI-assisted preliminary screening API for potential dyslexia/ADHD risk "
            "indicators from handwriting and writing samples. This is NOT a diagnostic "
            "tool — see the disclaimer field on every response."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AssessmentError)
    async def assessment_error_handler(request: Request, exc: AssessmentError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "error_code": exc.error_code},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # Handlers registered this way run inside Starlette's ExceptionMiddleware,
        # which sits INSIDE CORSMiddleware -- so this response still gets CORS
        # headers attached. An exception that instead falls through uncaught
        # hits the outer ServerErrorMiddleware, whose response has no CORS
        # headers; on a cross-origin request the browser reports that as a
        # generic, undiagnosable "Failed to fetch" instead of a real error.
        logger.exception("Unhandled exception processing %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "error_code": "internal_error"},
        )

    app.include_router(routes_health.router)
    app.include_router(routes_handwriting.router)
    app.include_router(routes_text.router)
    app.include_router(routes_combined.router)
    app.include_router(routes_vision.router)
    app.include_router(routes_vision_unified.router)

    return app


app = create_app()
