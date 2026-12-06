"""FastAPI application entry point for BriefReady."""

from contextlib import asynccontextmanager
import json
import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.analyze import router as analyze_router
from app.api.briefs import router as briefs_router
from app.core.config import settings
from app.knowledge_base import load_kb_file
from app.schemas.analysis import ErrorResponse

logger = logging.getLogger(__name__)

_REQUIRED_KB_FILES = (
    "domains.json",
    "website_parameters.json",
    "vague_terms.json",
    "validation_rules.json",
)


def validate_startup_state() -> None:
    """Validate runtime configuration and required knowledge-base JSON files."""
    settings.validate_production_config()
    for filename in _REQUIRED_KB_FILES:
        try:
            load_kb_file(filename)
        except (FileNotFoundError, json.JSONDecodeError, ValueError, OSError) as exc:
            raise RuntimeError(
                f"Required knowledge-base file '{filename}' could not be loaded."
            ) from exc


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_startup_state()
    yield


app = FastAPI(
    title="BriefReady API",
    description="Converts vague project requests into structured, evidence-based project briefs.",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler ensuring internal details are never leaked."""
    logger.error(
        "Unhandled application error (path=%s, exception_type=%s)",
        request.url.path,
        type(exc).__name__,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            detail="An unexpected internal server error occurred.",
            error_code="INTERNAL_ERROR",
        ).model_dump(),
    )


app.include_router(analyze_router)
app.include_router(briefs_router)
