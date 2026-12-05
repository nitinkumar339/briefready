"""API routes for formatting edited draft briefs for copy/export."""

from __future__ import annotations

from fastapi import APIRouter

from app.pipeline.brief_generator import format_brief_for_export
from app.schemas.analysis import BriefExportRequest, BriefExportResponse

router = APIRouter()


@router.post(
    "/api/briefs",
    response_model=BriefExportResponse,
    tags=["briefs"],
)
def export_brief(payload: BriefExportRequest) -> BriefExportResponse:
    """Format an edited draft brief (and optional questions) for client-controlled export."""
    formatted = format_brief_for_export(
        brief=payload.brief,
        questions=payload.questions,
        export_format=payload.format,
    )
    return BriefExportResponse(formatted_text=formatted, format=payload.format)
