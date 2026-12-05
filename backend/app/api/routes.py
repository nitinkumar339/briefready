"""FastAPI router definitions for BriefReady."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.schemas.analysis import AnalyzeRequest, AnalyzeResponse, ErrorResponse
from app.services.analyzer import run_analysis
from app.services.qwen_client import (
    OllamaModelNotFoundError,
    OllamaTimeoutError,
    OllamaUnavailableError,
    QwenInvalidResponseError,
)

router = APIRouter()


@router.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Lightweight health check endpoint for local verification and deployment."""
    return {"status": "ok"}


@router.post(
    "/api/analyze",
    response_model=AnalyzeResponse,
    responses={
        400: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
    tags=["analysis"],
)
async def analyze_project_request(payload: AnalyzeRequest) -> AnalyzeResponse | JSONResponse:
    """Analyze a raw project request into structured, evidence-based output."""
    try:
        return await run_analysis(payload.project_request)
    except OllamaModelNotFoundError as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=ErrorResponse(
                detail=str(exc),
                error_code="MODEL_NOT_FOUND",
            ).model_dump(),
        )
    except OllamaUnavailableError as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=ErrorResponse(
                detail=str(exc),
                error_code="AI_SERVICE_UNAVAILABLE",
            ).model_dump(),
        )
    except OllamaTimeoutError as exc:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content=ErrorResponse(
                detail=str(exc),
                error_code="AI_TIMEOUT",
            ).model_dump(),
        )
    except QwenInvalidResponseError as exc:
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
