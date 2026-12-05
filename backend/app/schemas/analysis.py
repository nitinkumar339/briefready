"""Pydantic models for POST /api/analyze request and response payloads."""

from typing import Literal
from pydantic import BaseModel, Field, field_validator

TO_BE_CONFIRMED = "To be confirmed"


class AnalyzeRequest(BaseModel):
    """Incoming request payload containing raw client project text."""

    project_request: str = Field(
        ...,
        min_length=1,
        max_length=20000,
        description="Raw project request text pasted from chat, email, or notes.",
    )

    @field_validator("project_request")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        """Ensure the request contains non-whitespace characters."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("project_request must not be empty or whitespace only.")
        return stripped


class ConfirmedItem(BaseModel):
    """A requirement explicitly supported by evidence in the original request."""

    id: str = Field(..., description="Unique identifier for the confirmed item (e.g., 'conf-1').")
    requirement: str = Field(..., description="Clear statement of the confirmed requirement.")
    evidence: str = Field(
        ...,
        min_length=1,
        description="Exact quote or phrase from the original project_request.",
    )
    category: str | None = Field(
        default=None,
        description="Optional requirement category (e.g., 'scope', 'timeline', 'budget', 'platform').",
    )


class UnclearItem(BaseModel):
    """An ambiguous or underspecified statement supported by evidence in the original request."""

    id: str = Field(..., description="Unique identifier for the unclear item (e.g., 'unc-1').")
    item: str = Field(..., description="Summary of the ambiguous requirement or statement.")
    reason: str = Field(..., description="Why this item is unclear or needs clarification.")
    evidence: str = Field(
        ...,
        min_length=1,
        description="Exact quote or phrase from the original project_request.",
    )


class MissingItem(BaseModel):
    """An essential project detail absent from the request. No evidence is fabricated."""

    id: str = Field(..., description="Unique identifier for the missing item (e.g., 'miss-1').")
    item: str = Field(..., description="Name of the missing information (e.g., 'Target launch date').")
    impact: str = Field(..., description="Why this missing detail matters before starting work.")


class QuestionItem(BaseModel):
    """A prioritized clarification question to ask the client."""

    id: str = Field(..., description="Unique identifier for the question (e.g., 'q-1').")
    question: str = Field(..., description="Actionable question for the client.")
    priority: Literal["high", "medium", "low"] = Field(
        ...,
        description="Priority level based on scope/delivery risk.",
    )
    related_to: str = Field(
        ...,
        description="ID or topic of the unclear/missing item this question addresses.",
    )


class DeliverableItem(BaseModel):
    """A proposed deliverable derived from the request."""

    id: str = Field(..., description="Unique identifier for the deliverable (e.g., 'del-1').")
    title: str = Field(..., description="Short deliverable title.")
    description: str = Field(..., description="Description of the deliverable.")
    status: Literal["confirmed", "to_be_confirmed"] = Field(
        ...,
        description="Whether this deliverable is directly confirmed or requires client confirmation.",
    )


class ProjectBrief(BaseModel):
    """Editable project brief built strictly from confirmed information.

    Any unresolved field must display 'To be confirmed'.
    """

    project_title: str = Field(default=TO_BE_CONFIRMED)
    overview: str = Field(default=TO_BE_CONFIRMED)
    objectives: list[str] = Field(default_factory=lambda: [TO_BE_CONFIRMED])
    target_users: str = Field(default=TO_BE_CONFIRMED)
    confirmed_scope: list[str] = Field(default_factory=lambda: [TO_BE_CONFIRMED])
    out_of_scope: list[str] = Field(default_factory=lambda: [TO_BE_CONFIRMED])
    timeline: str = Field(default=TO_BE_CONFIRMED)
    budget: str = Field(default=TO_BE_CONFIRMED)
    constraints_and_assumptions: list[str] = Field(default_factory=lambda: [TO_BE_CONFIRMED])


class AnalyzeResponse(BaseModel):
    """Full structured analysis response returned by POST /api/analyze."""

    confirmed: list[ConfirmedItem]
    unclear: list[UnclearItem]
    missing: list[MissingItem]
    questions: list[QuestionItem]
    deliverables: list[DeliverableItem]
    project_brief: ProjectBrief


class ErrorResponse(BaseModel):
    """Standard error payload."""

    detail: str
    error_code: str
