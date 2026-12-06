"""API routes for health checks and project request analysis."""

from __future__ import annotations

import logging

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.schemas.analysis import AnalysisResult, AnalyzeRequest, ErrorResponse
from app.services.analysis_service import analyze_project_request
from app.services.llm_client import (
    LLMClientError,
    LLMInvalidResponseError,
    LLMModelNotFoundError,
    LLMTimeoutError,
    LLMUnavailableError,
)

logger = logging.getLogger(__name__)
router = APIRouter()

_LLM_ERROR_RESPONSES: tuple[tuple[type[LLMClientError], int, str, str], ...] = (
    (
        LLMModelNotFoundError,
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "MODEL_NOT_FOUND",
        "Configured LLM model was not found on the AI provider.",
    ),
    (
        LLMUnavailableError,
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "AI_SERVICE_UNAVAILABLE",
        "AI service is currently unavailable. Please try again later.",
    ),
    (
        LLMTimeoutError,
        status.HTTP_502_BAD_GATEWAY,
        "AI_TIMEOUT",
        "AI analysis timed out while waiting for the LLM service.",
    ),
    (
        LLMInvalidResponseError,
        status.HTTP_502_BAD_GATEWAY,
        "UPSTREAM_AI_ERROR",
        "AI provider returned an invalid response.",
    ),
    (
        LLMClientError,
        status.HTTP_502_BAD_GATEWAY,
        "UPSTREAM_AI_ERROR",
        "AI provider request failed.",
    ),
)


def _error_response(status_code: int, error_code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=ErrorResponse(detail=detail, error_code=error_code).model_dump(),
    )


@router.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Lightweight health check endpoint for local verification and deployment."""
    return {"status": "ok"}


@router.post(
    "/api/analyze",
    response_model=AnalysisResult,
    responses={
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
    tags=["analysis"],
)
async def analyze_endpoint(payload: AnalyzeRequest) -> AnalysisResult | JSONResponse:
    """Run the seven-stage analysis pipeline on a raw client project request."""
    try:
        return await analyze_project_request(
            text=payload.text,
            client_answers=payload.client_answers,
            previous_findings=payload.previous_findings,
        )
    except LLMClientError as exc:
        for exc_type, status_code, error_code, detail in _LLM_ERROR_RESPONSES:
            if isinstance(exc, exc_type):
                logger.warning(
                    "Analyze request failed (endpoint=/api/analyze, exception_type=%s, status=%d, error_code=%s)",
                    type(exc).__name__,
                    status_code,
                    error_code,
                )
                return _error_response(status_code, error_code, detail)
        return _error_response(
            status.HTTP_502_BAD_GATEWAY,
            "UPSTREAM_AI_ERROR",
            "AI provider request failed.",
        )
    except Exception as exc:
        logger.error(
            "Unexpected error during analyze request (endpoint=/api/analyze, exception_type=%s)",
            type(exc).__name__,
        )
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "An unexpected error occurred while analyzing the request.",
        )
