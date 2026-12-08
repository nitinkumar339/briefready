"""Stage 4 — Status Labeler (LLM) with verified offsets, source isolation, and safe fallback."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

from app.pipeline.extractor import ExtractedStatement
from app.pipeline.parameter_selector import ParameterSpec
from app.prompts.stage_prompts import build_status_labeler_prompt
from app.schemas.analysis import Evidence, EvidenceSource, Finding, PriorityLevel
from app.services.llm_client import LLMClient, LLMInvalidResponseError

_OFFSET_HINT_TOLERANCE = 3


class LabeledFindingDraft(BaseModel):
    """Draft finding emitted by Stage 4 (must never emit Conflict)."""

    parameter_id: str
    label: str
    status: Literal["Confirmed", "Unclear", "Missing"]
    quote: str | None = None
    quote_start: int | None = None
    quote_end: int | None = None
    reason: str
    priority: PriorityLevel


class StatusLabelerOutput(BaseModel):
    """Structured output schema for Stage 4."""

    findings: list[LabeledFindingDraft] = Field(default_factory=list)


def _find_all_occurrences(
    needle: str,
    haystack: str,
    *,
    case_sensitive: bool,
) -> list[tuple[int, int]]:
    """Return all `(start, end)` spans where `needle` occurs in `haystack`."""
    if not needle:
        return []

    src = haystack if case_sensitive else haystack.lower()
    sub = needle if case_sensitive else needle.lower()
    spans: list[tuple[int, int]] = []
    pos = 0
    step = len(sub)

    while pos <= len(src) - step:
        idx = src.find(sub, pos)
        if idx == -1:
            break
        spans.append((idx, idx + step))
        pos = idx + 1

    return spans


def _attach_verified_source_evidence(
    text: str,
    quote: str | None,
    source: EvidenceSource,
    source_id: str,
    hint_start: int | None = None,
    hint_end: int | None = None,
) -> tuple[list[Evidence], str | None, int | None, int | None]:
    """Locate verbatim `quote` inside `text` to build source-attributed Evidence.

    - Recovers offsets deterministically when the quote occurs uniquely in `text`.
    - For repeated phrases, uses `(hint_start, hint_end)` only when exact or uniquely
      within `_OFFSET_HINT_TOLERANCE`; otherwise rejects without guessing.
    - Never returns unverified offsets or raw quote when evidence cannot be verified.
    """
    if not text or not quote or not quote.strip():
        return [], None, None, None

    exact_candidate = quote.strip()
    stripped_candidate = exact_candidate.strip("\"'")
    if not stripped_candidate:
        return [], None, None, None

    spans = _find_all_occurrences(exact_candidate, text, case_sensitive=True)
    matched_len = len(exact_candidate)

    if not spans and stripped_candidate != exact_candidate:
        spans = _find_all_occurrences(stripped_candidate, text, case_sensitive=True)
        matched_len = len(stripped_candidate)

    if not spans:
        spans = _find_all_occurrences(exact_candidate, text, case_sensitive=False)
        matched_len = len(exact_candidate)

    if not spans and stripped_candidate != exact_candidate:
        spans = _find_all_occurrences(stripped_candidate, text, case_sensitive=False)
        matched_len = len(stripped_candidate)

    if not spans:
        return [], None, None, None

    chosen_span: tuple[int, int] | None = None
    if len(spans) == 1:
        chosen_span = spans[0]
    elif hint_start is not None and 0 <= hint_start < len(text):
        hint_end_valid = True
        if hint_end is not None:
            if (
                hint_end <= hint_start
                or hint_end > len(text) + _OFFSET_HINT_TOLERANCE
                or abs((hint_end - hint_start) - matched_len) > _OFFSET_HINT_TOLERANCE
            ):
                hint_end_valid = False

        if hint_end_valid:
            if hint_end is not None and (hint_start, hint_end) in spans:
                chosen_span = (hint_start, hint_end)
            else:
                close_spans = [
                    (start, end)
                    for start, end in spans
                    if abs(start - hint_start) <= _OFFSET_HINT_TOLERANCE
                    and (hint_end is None or abs(end - hint_end) <= _OFFSET_HINT_TOLERANCE)
                ]
                if len(close_spans) == 1:
                    chosen_span = close_spans[0]

    if chosen_span is None:
        return [], None, None, None

    start, end = chosen_span
    matched = text[start:end]
    return (
        [
            Evidence(
                source=source,
                source_id=source_id,
                quote=matched,
                quote_start=start,
                quote_end=end,
            )
        ],
        matched,
        start,
        end,
    )


def _statement_offset_hint(
    parameter_id: str,
    quote: str | None,
    statements: list[ExtractedStatement],
) -> tuple[int | None, int | None]:
    """Return a matching statement's `(quote_start, quote_end)` hint if unambiguous."""
    if not quote:
        return None, None
    cleaned = quote.strip().strip("\"'").lower()
    if not cleaned:
        return None, None

    matches = [
        (stmt.quote_start, stmt.quote_end)
        for stmt in statements
        if stmt.parameter_id == parameter_id
        and stmt.quote.strip().strip("\"'").lower() == cleaned
        and stmt.quote_start is not None
    ]
    if len(matches) == 1:
        return matches[0]
    return None, None


def _select_relevant_previous_findings(
    previous_findings: list[Finding] | None,
    param_map: dict[str, ParameterSpec],
) -> tuple[list[Finding], dict[str, Finding], set[str]]:
    """Scope `previous_findings` strictly to parameters currently in `param_map`."""
    if not previous_findings:
        return [], {}, set()

    scoped: list[Finding] = []
    best_by_param: dict[str, Finding] = {}
    conflict_params: set[str] = set()

    for prev in previous_findings:
        if prev.parameter_id not in param_map:
            continue
        scoped.append(prev)
        if prev.status == "Conflict":
            conflict_params.add(prev.parameter_id)
        existing = best_by_param.get(prev.parameter_id)
        if existing is None or (prev.status == "Conflict" and existing.status != "Conflict"):
            best_by_param[prev.parameter_id] = prev

    return scoped, best_by_param, conflict_params


def _previous_finding_identity(
    parameter_id: str,
    best_by_param: dict[str, Finding],
) -> tuple[str, object]:
    """Return preserved `(finding_id, resolution)` for `parameter_id` if present."""
    prev = best_by_param.get(parameter_id)
    if prev is None:
        return "", None
    return prev.finding_id, prev.resolution


def _filter_source_statements(
    statements: list[ExtractedStatement],
    source: EvidenceSource,
    source_id: str,
) -> list[ExtractedStatement]:
    """Exclude statements explicitly attributed to a different source/client answer."""
    filtered: list[ExtractedStatement] = []
    for stmt in statements:
        if stmt.source == "client_answer" and (
            source != "client_answer" or stmt.source_id != source_id
        ):
            continue
        filtered.append(stmt)
    return filtered


async def label_statuses(
    text: str,
    statements: list[ExtractedStatement],
    parameter_specs: list[ParameterSpec],
    llm_client: LLMClient,
    *,
    source: EvidenceSource = "original_request",
    source_id: str = "original_request",
    previous_findings: list[Finding] | None = None,
) -> tuple[list[Finding], list[str]]:
    """Assign Confirmed, Unclear, or Missing with retry-once and Unclear downgrade fallback."""
    warnings: list[str] = []
    param_map = {p.id: p for p in parameter_specs}
    applicable_payload = [
        {
            "id": p.id,
            "label": p.label,
            "default_priority": p.default_priority,
            "applicability": p.applicability,
        }
        for p in parameter_specs
        if p.applicability == "Applicable"
    ]
    source_statements = _filter_source_statements(statements, source, source_id)
    extracted_payload = [s.model_dump() for s in source_statements]

    scoped_prev, prev_by_param, prev_conflict_params = _select_relevant_previous_findings(
        previous_findings, param_map
    )
    prev_payload = (
        [
            {
                "finding_id": f.finding_id,
                "parameter_id": f.parameter_id,
                "status": f.status,
                "reason": f.reason,
                **({"resolution_state": f.resolution.state} if f.resolution else {}),
            }
            for f in scoped_prev
        ]
        if scoped_prev
        else None
    )
    prompt = build_status_labeler_prompt(
        text,
        extracted_payload,
        applicable_payload,
        source=source,
        previous_findings_json=prev_payload,
    )

    for attempt in range(2):
        try:
            output = await llm_client.generate_json(prompt, StatusLabelerOutput)
            findings: list[Finding] = []
            for draft in output.findings:
                spec = param_map.get(draft.parameter_id)
                status = draft.status
                reason = draft.reason

                if status in ("Confirmed", "Unclear"):
                    hint_start, hint_end = draft.quote_start, draft.quote_end
                    if hint_start is None:
                        hint_start, hint_end = _statement_offset_hint(
                            draft.parameter_id, draft.quote, source_statements
                        )
                    evidence, matched, q_start, q_end = _attach_verified_source_evidence(
                        text,
                        draft.quote,
                        source,
                        source_id,
                        hint_start=hint_start,
                        hint_end=hint_end,
                    )
                    if not evidence:
                        warnings.append(
                            f"Cleared unverified {status} evidence for '{draft.parameter_id}'."
                        )
                    if (
                        source == "original_request"
                        and draft.parameter_id in prev_conflict_params
                        and status == "Confirmed"
                    ):
                        status = "Unclear"
                        note = "(Retained as Unclear due to unresolved contradiction in previous findings.)"
                        if note not in reason:
                            reason = f"{reason} {note}".strip()
                else:
                    evidence, matched, q_start, q_end = [], None, None, None

                finding_id, resolution = _previous_finding_identity(
                    draft.parameter_id, prev_by_param
                )
                findings.append(
                    Finding(
                        finding_id=finding_id,
                        parameter_id=draft.parameter_id,
                        label=spec.label if spec else draft.label,
                        status=status,
                        evidence=evidence,
                        resolution=resolution,
                        quote=matched,
                        quote_start=q_start,
                        quote_end=q_end,
                        reason=reason,
                        priority=spec.default_priority if spec else draft.priority,
                        applicability=spec.applicability if spec else "Undetermined",
                    )
                )
            return findings, warnings
        except LLMInvalidResponseError:
            if attempt == 0:
                continue
            warnings.append(
                "Status labeling failed validation after retry; extracted items were downgraded to Unclear."
            )
            downgraded: list[Finding] = []
            for stmt in source_statements:
                spec = param_map.get(stmt.parameter_id)
                evidence, matched, q_start, q_end = _attach_verified_source_evidence(
                    text,
                    stmt.quote,
                    source,
                    source_id,
                    hint_start=stmt.quote_start,
                    hint_end=stmt.quote_end,
                )
                finding_id, resolution = _previous_finding_identity(
                    stmt.parameter_id, prev_by_param
                )
                downgraded.append(
                    Finding(
                        finding_id=finding_id,
                        parameter_id=stmt.parameter_id,
                        label=spec.label if spec else stmt.parameter_id.replace("_", " ").title(),
                        status="Unclear",
                        evidence=evidence,
                        resolution=resolution,
                        quote=matched,
                        quote_start=q_start,
                        quote_end=q_end,
                        reason=stmt.summary or "Downgraded to Unclear because status labeling failed validation.",
                        priority=spec.default_priority if spec else "Important",
                        applicability=spec.applicability if spec else "Undetermined",
                    )
                )
            return downgraded, warnings

    return [], warnings
