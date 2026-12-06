"""Pydantic schemas defining the Round 2 BriefReady API and pipeline contracts."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

TO_BE_CONFIRMED = "To be confirmed"
DRAFT_NOTICE = "Draft, not agreed"

FindingStatus = Literal["Confirmed", "Unclear", "Missing", "Conflict"]
PriorityLevel = Literal["Blocker", "Important", "Optional"]
ApplicabilityStatus = Literal["Applicable", "Not Applicable", "Undetermined"]
EvidenceSource = Literal["original_request", "client_answer"]
ResolutionSource = Literal["original_request", "client_answer", "validator", "conflict_rule"]
ResolutionState = Literal["unresolved", "resolved", "reopened"]


class ClientAnswer(BaseModel):
    """Structured client clarification answer linked to a parameter."""

    answer_id: str = Field(..., min_length=1)
    parameter_id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)

    @field_validator("answer_id", "parameter_id", "text")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        """Ensure required ClientAnswer fields contain non-whitespace characters."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field must not be empty or whitespace only.")
        return stripped


class Evidence(BaseModel):
    """Single verified verbatim quote with source attribution and zero-based offsets."""

    source: EvidenceSource
    source_id: str = Field(
        ...,
        min_length=1,
        description="'original_request' for original input, or the exact ClientAnswer.answer_id.",
    )
    quote: str = Field(..., min_length=1)
    quote_start: int = Field(..., ge=0)
    quote_end: int = Field(..., gt=0)

    @model_validator(mode="after")
    def validate_offsets(self) -> Evidence:
        """Ensure zero-based end-exclusive offsets are valid and match the quote length."""
        if self.quote_end <= self.quote_start:
            raise ValueError("quote_end must be greater than quote_start.")
        if (self.quote_end - self.quote_start) != len(self.quote):
            raise ValueError("quote_end - quote_start must equal len(quote).")
        return self


class ResolutionEvent(BaseModel):
    """Single status transition event recorded during re-analysis."""

    previous_status: FindingStatus
    new_status: FindingStatus
    source: ResolutionSource
    source_id: str = Field(
        ...,
        min_length=1,
        description="'original_request', ClientAnswer.answer_id, 'validator', or conflict rule_id.",
    )
    evidence_index: int | None = Field(
        default=None,
        ge=0,
        description="Index into Finding.evidence when verified evidence caused the transition; None for system-generated transitions.",
    )
    explanation: str


class ResolutionMetadata(BaseModel):
    """Resolution state and preserved transition history for a finding."""

    state: ResolutionState
    history: list[ResolutionEvent] = Field(default_factory=list)


class Finding(BaseModel):
    """Single validated requirement finding produced by the pipeline."""

    finding_id: str = ""
    parameter_id: str
    label: str
    status: FindingStatus
    evidence: list[Evidence] = Field(default_factory=list)
    resolution: ResolutionMetadata | None = None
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


class AnalyzeRequest(BaseModel):
    """Incoming request payload for POST /api/analyze."""

    text: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Original client project request (maximum 5,000 characters).",
    )
    client_answers: list[ClientAnswer] = Field(
        default_factory=list,
        description=(
            "Accumulated list of structured client clarification answers across all passes. "
            "Callers must include historical answers referenced by previous_findings so the "
            "stateless validator can revalidate all prior evidence against exact source texts."
        ),
    )
    previous_findings: list[Finding] = Field(
        default_factory=list,
        description=(
            "Previous findings from an earlier pass; every evidence item (and legacy flat quote) "
            "is revalidated against supplied text and accumulated client_answers."
        ),
    )

    @field_validator("text")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        """Ensure the request contains non-whitespace characters."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("text must not be empty or whitespace only.")
        return stripped

    @model_validator(mode="after")
    def unique_answer_ids(self) -> AnalyzeRequest:
        """Reject duplicate answer_id entries in client_answers."""
        seen: set[str] = set()
        for ans in self.client_answers:
            if ans.answer_id in seen:
                raise ValueError(f"Duplicate answer_id '{ans.answer_id}' in client_answers.")
            seen.add(ans.answer_id)
        return self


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
