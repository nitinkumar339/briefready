"""Pydantic schemas defining the Round 2 BriefReady API and pipeline contracts."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator

TO_BE_CONFIRMED = "To be confirmed"
DRAFT_NOTICE = "Draft, not agreed"

FindingStatus = Literal["Confirmed", "Unclear", "Missing", "Conflict"]
PriorityLevel = Literal["Blocker", "Important", "Optional"]
ApplicabilityStatus = Literal["Applicable", "Not Applicable", "Undetermined"]


class AnalyzeRequest(BaseModel):
    """Incoming request payload for POST /api/analyze."""

    text: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Original client project request (maximum 5,000 characters).",
    )
    client_answers: dict[str, str] | None = Field(
        default=None,
        description="Optional map of parameter_id (or question topic) to client answer for re-analysis.",
    )

    @field_validator("text")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        """Ensure the request contains non-whitespace characters."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("text must not be empty or whitespace only.")
        return stripped


class Finding(BaseModel):
    """Single validated requirement finding produced by the pipeline."""

    parameter_id: str
    label: str
    status: FindingStatus
    quote: str | None = None
    quote_start: int | None = None
    quote_end: int | None = None
    quote_2: str | None = None
    quote_2_start: int | None = None
    quote_2_end: int | None = None
    reason: str
    priority: PriorityLevel
    applicability: ApplicabilityStatus
    vague_term: str | None = None


class Question(BaseModel):
    """Prioritized client clarification question linked to a parameter."""

    parameter_id: str
    text: str
    priority: PriorityLevel


class ProjectBrief(BaseModel):
    """Template-generated draft project brief built strictly from validated findings."""

    draft_notice: str = Field(default=DRAFT_NOTICE)
    project_type: str = Field(default=TO_BE_CONFIRMED)
    project_objective: str = Field(default=TO_BE_CONFIRMED)
    target_audience: str = Field(default=TO_BE_CONFIRMED)
    website_type: str = Field(default=TO_BE_CONFIRMED)
    pages_and_scope: list[str] = Field(default_factory=lambda: [TO_BE_CONFIRMED])
    features: list[str] = Field(default_factory=lambda: [TO_BE_CONFIRMED])
    user_authentication: str = Field(default=TO_BE_CONFIRMED)
    payment_gateway: str = Field(default=TO_BE_CONFIRMED)
    design_direction: str = Field(default=TO_BE_CONFIRMED)
    responsive_requirements: str = Field(default=TO_BE_CONFIRMED)
    integrations: list[str] = Field(default_factory=lambda: [TO_BE_CONFIRMED])
    content_responsibility: str = Field(default=TO_BE_CONFIRMED)
    technology_constraints: str = Field(default=TO_BE_CONFIRMED)
    hosting_and_deployment: str = Field(default=TO_BE_CONFIRMED)
    timeline: str = Field(default=TO_BE_CONFIRMED)
    budget: str = Field(default=TO_BE_CONFIRMED)
    maintenance: str = Field(default=TO_BE_CONFIRMED)


class AnalysisResult(BaseModel):
    """Complete structured output returned by POST /api/analyze."""

    project_type: str | None = None
    classification_confidence: float = Field(ge=0.0, le=1.0)
    findings: list[Finding] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)
    brief: ProjectBrief = Field(default_factory=ProjectBrief)
    warnings: list[str] = Field(default_factory=list)


class BriefExportRequest(BaseModel):
    """Request payload for POST /api/briefs to format an edited brief for copy/export."""

    brief: ProjectBrief
    questions: list[Question] | None = None
    format: Literal["markdown", "plain"] = "markdown"


class BriefExportResponse(BaseModel):
    """Formatted brief text returned by POST /api/briefs."""

    formatted_text: str
    format: Literal["markdown", "plain"]


class ErrorResponse(BaseModel):
    """Standard error payload."""

    detail: str
    error_code: str
