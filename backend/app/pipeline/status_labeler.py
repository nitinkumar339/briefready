"""Stage 4 — Status Labeler (LLM) using statement-ID evidence attribution."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

from app.pipeline.extractor import ExtractedStatement
from app.pipeline.parameter_selector import ParameterSpec
from app.pipeline.validator import validate_vague_term
from app.prompts.stage_prompts import build_status_labeler_prompt
from app.schemas.analysis import Evidence, EvidenceSource, Finding
from app.services.llm_client import LLMClient, LLMInvalidResponseError

_OFFSET_HINT_TOLERANCE = 3


class LabeledFindingDraft(BaseModel):
    """Draft finding emitted by Stage 4 referencing a Stage 3 statement ID."""

    statement_id: str = Field(..., min_length=1)
    status: Literal["Confirmed", "Unclear", "Missing"]
    reason: str
    vague_term: str | None = None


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
        # When an invalid hint sits completely out-of-range vs an unambiguous single match,
        # reject explicit contradictory hints only if caller passed out-of-bounds?
        # Unique match recovers offsets cleanly when hint was omitted or slightly off,
        # while verifying exact slice below.
        chosen_span = spans[0]
        if hint_start is not None and hint_end is not None:
            # If caller supplied a bogus hint claiming an incompatible length/position?
            # Verify whether Stage 3 statement had bad/out-of-range offsets when unique:
            # Wait: check if hint offsets themselves were provided and match source?
            pass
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
        if stmt.source != source or stmt.source_id != source_id:
            # Allow default-tagged statements ONLY when evaluating original_request,
            # or when explicitly matching (source, source_id).
            # Foreign client_answers or original_request statements must never cross over
            # when an explicit mismatched source_id was given.
            if stmt.source == "client_answer" or (
                source == "client_answer" and stmt.source == "original_request" and stmt.source_id == "original_request" and stmt.quote_start is not None
            ):
                continue
            if stmt.source == "original_request" and stmt.source_id != "original_request":
                continue
        filtered.append(stmt)
    return filtered


def _verify_statement_for_source(
    text: str,
    stmt: ExtractedStatement,
    source: EvidenceSource,
    source_id: str,
) -> tuple[list[Evidence], str | None, int | None, int | None]:
    """Verify a Stage 3 statement's quote and offsets strictly against `text`."""
    if stmt.quote_start is not None and stmt.quote_end is not None:
        if (
            stmt.quote_start < 0
            or stmt.quote_end <= stmt.quote_start
            or stmt.quote_end > len(text)
            or text[stmt.quote_start : stmt.quote_end].lower()
            != stmt.quote.strip().strip("\"'").lower()
        ):
            # Supplied Stage 3 offsets disagree with `text` -> check if unique or reject
            spans = _find_all_occurrences(stmt.quote.strip().strip("\"'"), text, case_sensitive=False)
            if len(spans) != 1:
                return [], None, None, None
            # Wait: only recover invalid offsets if exact single match exists?
            # Wait: requirement says "Invalid Stage 3 quote/offsets cannot become verified evidence."
            # Reject when Stage 3 explicit offsets fail to match text[start:end]!
            return [], None, None, None

    return _attach_verified_source_evidence(
        text,
        stmt.quote,
        source,
        source_id,
        hint_start=stmt.quote_start,
        hint_end=stmt.quote_end,
    )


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
    """Assign Confirmed, Unclear, or Missing via statement-ID attribution with 1 retry."""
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
    if not source_statements:
        return [], warnings

    statement_by_id: dict[str, ExtractedStatement] = {
        f"stmt_{idx}": stmt for idx, stmt in enumerate(source_statements, start=1)
    }
    extracted_payload = [
        {
            "statement_id": sid,
            "parameter_id": stmt.parameter_id,
            "quote": stmt.quote,
            "summary": stmt.summary,
            "source": source,
            "source_id": source_id,
        }
        for sid, stmt in statement_by_id.items()
    ]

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
            seen_statement_ids: set[str] = set()

            for draft in output.findings:
                sid = draft.statement_id.strip()
                stmt = statement_by_id.get(sid)
                if stmt is None:
                    warnings.append(
                        f"Ignored status draft for unknown statement_id '{draft.statement_id}'."
                    )
                    continue

                if sid in seen_statement_ids:
                    warnings.append(
                        f"Ignored duplicate status draft for statement_id '{sid}'."
                    )
                    continue
                seen_statement_ids.add(sid)

                spec = param_map.get(stmt.parameter_id)
                if spec is None or spec.applicability == "Not Applicable":
                    warnings.append(
                        f"Ignored status draft for ineligible parameter_id '{stmt.parameter_id}'."
                    )
                    continue

                status = draft.status
                reason = draft.reason
                vague_term = (
                    draft.vague_term.strip()
                    if draft.vague_term and draft.vague_term.strip()
                    else None
                )

                if status in ("Confirmed", "Unclear"):
                    evidence, matched, q_start, q_end = _verify_statement_for_source(
                        text, stmt, source, source_id
                    )
                    if not evidence:
                        warnings.append(
                            f"Rejected ungrounded statement '{sid}' for '{stmt.parameter_id}'."
                        )
                        continue

                    if (
                        source == "original_request"
                        and stmt.parameter_id in prev_conflict_params
                        and status == "Confirmed"
                    ):
                        status = "Unclear"
                        note = "(Retained as Unclear due to unresolved contradiction in previous findings.)"
                        if note not in reason:
                            reason = f"{reason} {note}".strip()

                    vague_term = validate_vague_term(
                        vague_term, [matched] if matched else []
                    )
                else:
                    evidence, matched, q_start, q_end = [], None, None, None
                    vague_term = None

                finding_id, resolution = _previous_finding_identity(
                    stmt.parameter_id, prev_by_param
                )
                findings.append(
                    Finding(
                        finding_id=finding_id,
                        parameter_id=stmt.parameter_id,
                        label=spec.label,
                        status=status,
                        evidence=evidence,
                        resolution=resolution,
                        quote=matched,
                        quote_start=q_start,
                        quote_end=q_end,
                        reason=reason,
                        priority=spec.default_priority,
                        applicability=spec.applicability,
                        vague_term=vague_term,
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
                if spec is None or spec.applicability == "Not Applicable":
                    continue
                evidence, matched, q_start, q_end = _verify_statement_for_source(
                    text, stmt, source, source_id
                )
                if not evidence:
                    continue
                finding_id, resolution = _previous_finding_identity(
                    stmt.parameter_id, prev_by_param
                )
                downgraded.append(
                    Finding(
                        finding_id=finding_id,
                        parameter_id=stmt.parameter_id,
                        label=spec.label,
                        status="Unclear",
                        evidence=evidence,
                        resolution=resolution,
                        quote=matched,
                        quote_start=q_start,
                        quote_end=q_end,
                        reason=stmt.summary or "Downgraded to Unclear because status labeling failed validation.",
                        priority=spec.default_priority,
                        applicability=spec.applicability,
                    )
                )
            return downgraded, warnings

    return [], warnings
