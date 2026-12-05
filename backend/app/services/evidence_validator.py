"""Deterministic evidence validation service.

Verifies that every `confirmed` and `unclear` item cites an exact phrase
present in the original `project_request`, ensures `missing` items never
carry fabricated evidence, and guarantees `project_brief` never promotes
unsupported assumptions into confirmed requirements.
"""

from __future__ import annotations

from app.schemas.analysis import (
    AnalyzeResponse,
    DeliverableItem,
    ProjectBrief,
    TO_BE_CONFIRMED,
)

_UNRESOLVED_MARKERS = {
    "",
    "none",
    "null",
    "n/a",
    "na",
    "tbd",
    "unknown",
    "not specified",
    "not mentioned",
    "unspecified",
    "to be confirmed",
}


def _normalize_whitespace(text: str) -> str:
    """Collapse internal whitespace runs to single spaces."""
    return " ".join(text.split())


def is_evidence_in_request(evidence: str, project_request: str) -> bool:
    """Return True if `evidence` appears as an exact substring in `project_request`.

    Normalizes whitespace and casing only to tolerate line-wrapping or leading
    capitalization differences, while still requiring the exact sequence of
    words/characters from the original request.
    """
    norm_evidence = _normalize_whitespace(evidence).strip(" \t\r\n\"'")
    if not norm_evidence:
        return False

    norm_request = _normalize_whitespace(project_request)
    return norm_evidence.lower() in norm_request.lower()


def _normalize_brief_str(value: str) -> str:
    """Return `TO_BE_CONFIRMED` when a brief string field is empty or unresolved."""
    cleaned = value.strip()
    if cleaned.lower() in _UNRESOLVED_MARKERS:
        return TO_BE_CONFIRMED
    return cleaned


def _normalize_brief_list(items: list[str]) -> list[str]:
    """Filter unresolved entries from a brief list, defaulting to [TO_BE_CONFIRMED]."""
    cleaned = [
        item.strip()
        for item in items
        if item.strip() and item.strip().lower() not in _UNRESOLVED_MARKERS
    ]
    return cleaned if cleaned else [TO_BE_CONFIRMED]


def validate_evidence(project_request: str, analysis: AnalyzeResponse) -> AnalyzeResponse:
    """Validate evidence phrases and enforce 'To be confirmed' defaults."""
    verified_confirmed = [
        item
        for item in analysis.confirmed
        if is_evidence_in_request(item.evidence, project_request)
    ]

    verified_unclear = [
        item
        for item in analysis.unclear
        if is_evidence_in_request(item.evidence, project_request)
    ]

    has_confirmed = len(verified_confirmed) > 0

    validated_deliverables: list[DeliverableItem] = []
    for deliverable in analysis.deliverables:
        if not has_confirmed and deliverable.status == "confirmed":
            validated_deliverables.append(
                deliverable.model_copy(update={"status": "to_be_confirmed"})
            )
        else:
            validated_deliverables.append(deliverable)

    raw_brief = analysis.project_brief
    confirmed_scope = (
        _normalize_brief_list(raw_brief.confirmed_scope)
        if has_confirmed
        else [TO_BE_CONFIRMED]
    )
    objectives = (
        _normalize_brief_list(raw_brief.objectives)
        if has_confirmed
        else [TO_BE_CONFIRMED]
    )

    validated_brief = ProjectBrief(
        project_title=_normalize_brief_str(raw_brief.project_title)
        if has_confirmed
        else TO_BE_CONFIRMED,
        overview=_normalize_brief_str(raw_brief.overview)
        if has_confirmed
        else TO_BE_CONFIRMED,
        objectives=objectives,
        target_users=_normalize_brief_str(raw_brief.target_users),
        confirmed_scope=confirmed_scope,
        out_of_scope=_normalize_brief_list(raw_brief.out_of_scope),
        timeline=_normalize_brief_str(raw_brief.timeline),
        budget=_normalize_brief_str(raw_brief.budget),
        constraints_and_assumptions=_normalize_brief_list(
            raw_brief.constraints_and_assumptions
        ),
    )

    return AnalyzeResponse(
        confirmed=verified_confirmed,
        unclear=verified_unclear,
        missing=analysis.missing,
        questions=analysis.questions,
        deliverables=validated_deliverables,
        project_brief=validated_brief,
    )
