"""API routes for formatting edited draft briefs for copy/export."""

from __future__ import annotations

import logging

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.pipeline.brief_generator import format_brief_for_export
from app.schemas.analysis import BriefExportRequest, BriefExportResponse, ErrorResponse

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/api/briefs",
    response_model=BriefExportResponse,
    responses={
        500: {"model": ErrorResponse},
    },
    tags=["briefs"],
)
def export_brief(payload: BriefExportRequest) -> BriefExportResponse | JSONResponse:
    """Format an edited draft brief (and optional questions) for client-controlled export."""
    try:
        formatted = format_brief_for_export(
            brief=payload.brief,
            questions=payload.questions,
            export_format=payload.format,
        )
        return BriefExportResponse(formatted_text=formatted, format=payload.format)
    except Exception as exc:
        logger.error(
            "Unexpected error during brief export (endpoint=/api/briefs, exception_type=%s)",
            type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                detail="An unexpected error occurred while formatting the brief.",
                error_code="INTERNAL_ERROR",
            ).model_dump(),
        )
