"""FastAPI router definitions for BriefReady."""

from fastapi import APIRouter, HTTPException, status

from app.schemas.analysis import AnalyzeRequest, AnalyzeResponse, ErrorResponse

router = APIRouter()


@router.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Lightweight health check endpoint for local verification and Render."""
    return {"status": "ok", "phase": "0"}


@router.post(
    "/api/analyze",
    response_model=AnalyzeResponse,
    responses={
        400: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        501: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
    },
    tags=["analysis"],
)
def analyze_project_request(payload: AnalyzeRequest) -> AnalyzeResponse:
    """Analyze a raw project request into structured, evidence-based output.

    Phase 0 placeholder: returns 501 Not Implemented until AI and validation
    services are implemented in subsequent phases.
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="POST /api/analyze is not implemented yet (Phase 0 foundation).",
    )
