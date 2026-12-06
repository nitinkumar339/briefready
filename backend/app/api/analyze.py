"""API routes for health checks and project request analysis."""

from __future__ import annotations

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.schemas.analysis import AnalysisResult, AnalyzeRequest, ErrorResponse
from app.services.analysis_service import analyze_project_request
from app.services.llm_client import (
    LLMInvalidResponseError,
    LLMModelNotFoundError,
    LLMTimeoutError,
    LLMUnavailableError,
)

router = APIRouter()


@router.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Lightweight health check endpoint for local verification and deployment."""
    return {"status": "ok"}


@router.post(
    "/api/analyze",
    response_model=AnalysisResult,
    responses={
        422: {"model": ErrorResponse},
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
    except LLMModelNotFoundError as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=ErrorResponse(
                detail=str(exc),
                error_code="MODEL_NOT_FOUND",
            ).model_dump(),
        )
    except LLMUnavailableError as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=ErrorResponse(
                detail=str(exc),
                error_code="AI_SERVICE_UNAVAILABLE",
            ).model_dump(),
        )
    except LLMTimeoutError as exc:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content=ErrorResponse(
                detail=str(exc),
                error_code="AI_TIMEOUT",
            ).model_dump(),
        )
    except LLMInvalidResponseError as exc:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content=ErrorResponse(
                detail=str(exc),
                error_code="UPSTREAM_AI_ERROR",
            ).model_dump(),
        )
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                detail="An unexpected error occurred while analyzing the request.",
                error_code="INTERNAL_ERROR",
            ).model_dump(),
        )
