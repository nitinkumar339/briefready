"""Stage 6 — Question Generator (LLM with deterministic template fallback)."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from app.core.config import settings
from app.knowledge_base import load_kb_file
from app.pipeline.parameter_selector import ParameterSpec
from app.prompts.stage_prompts import build_question_generator_prompt
from app.schemas.analysis import Finding, PriorityLevel, Question
from app.services.llm_client import LLMClient, LLMInvalidResponseError

_PRIORITY_ORDER: dict[PriorityLevel, int] = {
    "Blocker": 0,
    "Important": 1,
    "Optional": 2,
}
_STATUS_ORDER: dict[str, int] = {
    "Conflict": 0,
    "Unclear": 1,
    "Missing": 2,
}
_UNRESOLVED_STATUSES = {"Unclear", "Missing", "Conflict"}


class QuestionGeneratorOutput(BaseModel):
    """Structured output schema for Stage 6."""

    questions: list[Question] = Field(default_factory=list)


def _vague_question_map() -> dict[str, str]:
    """Load vague-term clarification templates keyed by lowercase term."""
    kb = load_kb_file("vague_terms.json")
    return {
        str(entry["term"]).lower(): str(entry["question_template"])
        for entry in kb.get("vague_terms", [])
        if entry.get("term") and entry.get("question_template")
    }


def _highest_priority(findings: list[Finding]) -> PriorityLevel:
    """Return the highest priority across a group of findings."""
    return min(findings, key=lambda f: _PRIORITY_ORDER[f.priority]).priority


def _normalize_question_key(text: str) -> str:
    """Normalize question wording for duplicate detection."""
    collapsed = re.sub(r"\s+", " ", text.strip().lower())
    return collapsed.rstrip("?.! ")


def _conflict_quotes(conflict: Finding) -> tuple[str | None, str | None]:
    """Extract both sides of a Conflict finding from flat fields or Evidence list."""
    q1 = conflict.quote.strip() if conflict.quote and conflict.quote.strip() else None
    q2 = conflict.quote_2.strip() if conflict.quote_2 and conflict.quote_2.strip() else None
    if (q1 is None or q2 is None) and conflict.evidence:
        ev_quotes = [ev.quote.strip() for ev in conflict.evidence if ev.quote and ev.quote.strip()]
        if q1 is None and len(ev_quotes) >= 1:
            q1 = ev_quotes[0]
        if q2 is None and len(ev_quotes) >= 2:
            q2 = ev_quotes[1]
    return q1, q2


def _conflict_identity(finding: Finding) -> tuple[str, str | None, str | None]:
    """Stable conflict deduplication key covering both sides of the contradiction."""
    q1, q2 = _conflict_quotes(finding)
    return (finding.parameter_id, q1, q2)


def _select_representative_findings(gap_findings: list[Finding]) -> list[Finding]:
    """Consolidate unresolved findings without dropping conflicts or higher priorities.

    - Distinct Conflict findings (by `(parameter_id, quote, quote_2)`) are always preserved.
    - Non-conflict findings (`Unclear` / `Missing`) are deduplicated per `parameter_id`,
      keeping the highest-severity status (`Unclear` over `Missing`) and highest priority.
    - If a `parameter_id` already has a `Conflict`, redundant non-conflict findings for that
      same `parameter_id` are suppressed so the conflict question is not duplicated or shadowed.
    """
    conflicts: list[Finding] = []
    seen_conflicts: set[tuple[str, str | None, str | None]] = set()
    conflict_params: set[str] = set()
    non_conflicts_by_param: dict[str, list[Finding]] = {}

    for finding in gap_findings:
        if finding.status == "Conflict":
            key = _conflict_identity(finding)
            if key not in seen_conflicts:
                seen_conflicts.add(key)
                conflicts.append(finding)
                conflict_params.add(finding.parameter_id)
        else:
            non_conflicts_by_param.setdefault(finding.parameter_id, []).append(finding)

    selected: list[Finding] = list(conflicts)
    for param_id, group in non_conflicts_by_param.items():
        if param_id in conflict_params:
            continue
        best = min(
            group,
            key=lambda f: (_STATUS_ORDER.get(f.status, 99), _PRIORITY_ORDER[f.priority]),
        )
        best_priority = _highest_priority(group)
        if best.priority != best_priority:
            best = best.model_copy(update={"priority": best_priority})
        selected.append(best)

    selected.sort(key=lambda f: (_PRIORITY_ORDER[f.priority], _STATUS_ORDER.get(f.status, 99)))
    return selected


def _build_template_question_text(
    finding: Finding,
    param_map: dict[str, ParameterSpec],
    vague_templates: dict[str, str],
) -> str:
    """Select the most specific deterministic question text for a finding."""
    if finding.status == "Conflict":
        raw_q1, raw_q2 = _conflict_quotes(finding)
        q1 = raw_q1 or "one requirement"
        q2 = raw_q2 or "another requirement"
        return (
            f"There appears to be a conflict regarding {finding.label} "
            f"('{q1}' vs '{q2}'). Which requirement should apply?"
        )

    # Neutral clarification for static-site vs. online ordering/payment scope trade-offs
    if finding.parameter_id == "website_type" and finding.status == "Unclear":
        ev_text = " ".join(
            [
                finding.reason or "",
                finding.quote or "",
                finding.quote_2 or "",
                *(ev.quote for ev in (finding.evidence or [])),
            ]
        ).lower()
        if ("static" in ev_text or "brochure" in ev_text) and (
            "payment" in ev_text or "checkout" in ev_text or "ecommerce" in ev_text or "e-commerce" in ev_text
        ):
            if any(w in ev_text for w in ("bakery", "pastry", "menu")):
                return (
                    "Would you like customers to place orders and pay directly on your website, "
                    "or should the website only display your bakery's products and menu?"
                )
            return (
                "Would you like customers to place orders and pay directly on your website, "
                "or should the website only display your products and services?"
            )

    if finding.vague_term and finding.vague_term.lower() in vague_templates:
        return vague_templates[finding.vague_term.lower()]

    if finding.parameter_id in param_map:
        base_question = param_map[finding.parameter_id].question_template
        quote_text = (
            finding.quote.strip()
            if finding.quote and finding.quote.strip()
            else next(
                (ev.quote.strip() for ev in (finding.evidence or []) if ev.quote and ev.quote.strip()),
                "",
            )
        )
        if finding.status == "Unclear" and quote_text:
            lower_q = quote_text.lower()
            if finding.parameter_id == "timeline" and "next month" in lower_q:
                return "You mentioned launching next month. Do you have a specific launch date in mind?"
            if lower_q not in base_question.lower():
                return f'You mentioned "{quote_text}". {base_question}'
        return base_question
    return f"Could you clarify the requirements for {finding.label}?"


def _fallback_questions(
    gap_findings: list[Finding],
    param_map: dict[str, ParameterSpec],
) -> list[Question]:
    """Generate deterministic questions from KB templates for all unresolved findings."""
    vague_templates = _vague_question_map()
    selected = _select_representative_findings(gap_findings)

    questions: list[Question] = []
    seen_param_texts: set[tuple[str, str]] = set()
    for finding in selected:
        text = _build_template_question_text(finding, param_map, vague_templates)
        dedupe_key = (finding.parameter_id, _normalize_question_key(text))
        if dedupe_key in seen_param_texts:
            continue
        seen_param_texts.add(dedupe_key)
        questions.append(
            Question(
                parameter_id=finding.parameter_id,
                text=text,
                priority=finding.priority,
            )
        )
    questions.sort(key=lambda q: _PRIORITY_ORDER[q.priority])
    return questions


def _has_conflict_context(question_text: str, conflict: Finding) -> bool:
    """Return True only if an LLM conflict question preserves contradictory context."""
    lower_text = question_text.lower()
    q1, q2 = _conflict_quotes(conflict)
    if q1 and q2:
        return q1.lower() in lower_text and q2.lower() in lower_text
    if q1 or q2:
        present = (q1 and q1.lower() in lower_text) or (q2 and q2.lower() in lower_text)
        mentions_conflict = "conflict" in lower_text or "contradict" in lower_text or "vs" in lower_text
        return bool(present and mentions_conflict)
    return "conflict" in lower_text or "contradict" in lower_text or "vs" in lower_text


async def generate_questions(
    validated_findings: list[Finding],
    parameter_specs: list[ParameterSpec],
    llm_client: LLMClient,
) -> tuple[list[Question], list[str]]:
    """Generate prioritized, non-duplicate clarification questions."""
    warnings: list[str] = []
    eligible_param_map = {
        p.id: p for p in parameter_specs if p.applicability != "Not Applicable"
    }
    confirmed_params = {
        f.parameter_id
        for f in validated_findings
        if f.status == "Confirmed" and f.parameter_id in eligible_param_map
    }

    gap_findings = [
        f
        for f in validated_findings
        if f.status in _UNRESOLVED_STATUSES
        and f.applicability != "Not Applicable"
        and f.parameter_id in eligible_param_map
        and (f.status == "Conflict" or f.parameter_id not in confirmed_params)
    ]
    if not gap_findings:
        return [], warnings

    if not settings.question_llm_phrasing_enabled:
        return _fallback_questions(gap_findings, eligible_param_map), warnings

    vague_templates = _vague_question_map()
    representative = _select_representative_findings(gap_findings)

    templates = {
        f.parameter_id: _build_template_question_text(f, eligible_param_map, vague_templates)
        for f in representative
    }
    findings_payload = []
    for f in representative:
        q1, q2 = _conflict_quotes(f) if f.status == "Conflict" else (f.quote, f.quote_2)
        payload_item = {
            "parameter_id": f.parameter_id,
            "label": f.label,
            "status": f.status,
            "priority": f.priority,
            "reason": f.reason,
        }
        if q1:
            payload_item["quote"] = q1
        if q2:
            payload_item["quote_2"] = q2
        if f.vague_term:
            payload_item["vague_term"] = f.vague_term
        findings_payload.append(payload_item)

    prompt = build_question_generator_prompt(findings_payload, templates)

    output: QuestionGeneratorOutput | None = None
    for attempt in range(2):
        try:
            output = await llm_client.generate_json(prompt, QuestionGeneratorOutput)
            break
        except LLMInvalidResponseError:
            if attempt == 0:
                continue
            warnings.append(
                "Question generation output could not be parsed after retry; used knowledge-base question templates."
            )
            return _fallback_questions(gap_findings, eligible_param_map), warnings

    assert output is not None

    # Index expected priorities and conflicts by parameter_id without list-order downgrade
    param_priorities: dict[str, PriorityLevel] = {}
    conflicts_by_param: dict[str, list[Finding]] = {}

    for finding in representative:
        existing_prio = param_priorities.get(finding.parameter_id)
        if existing_prio is None or _PRIORITY_ORDER[finding.priority] < _PRIORITY_ORDER[existing_prio]:
            param_priorities[finding.parameter_id] = finding.priority

        if finding.status == "Conflict":
            conflicts_by_param.setdefault(finding.parameter_id, []).append(finding)

    final_questions: list[Question] = []
    seen_non_conflict_params: set[str] = set()
    covered_conflict_keys: set[tuple[str, str | None, str | None]] = set()
    seen_param_texts: set[tuple[str, str]] = set()

    for q in output.questions:
        cleaned_text = q.text.strip()
        if not cleaned_text or q.parameter_id not in param_priorities:
            continue

        norm_text = _normalize_question_key(cleaned_text)
        dedupe_key = (q.parameter_id, norm_text)
        if not norm_text or dedupe_key in seen_param_texts:
            continue

        param_conflicts = conflicts_by_param.get(q.parameter_id, [])
        if param_conflicts:
            matched_conflict = next(
                (
                    c
                    for c in param_conflicts
                    if _conflict_identity(c) not in covered_conflict_keys
                    and _has_conflict_context(cleaned_text, c)
                ),
                None,
            )
            if matched_conflict is not None:
                key = _conflict_identity(matched_conflict)
                covered_conflict_keys.add(key)
                seen_param_texts.add(dedupe_key)
                final_questions.append(
                    Question(
                        parameter_id=q.parameter_id,
                        text=cleaned_text,
                        priority=param_priorities[q.parameter_id],
                    )
                )
            continue

        if q.parameter_id in seen_non_conflict_params:
            continue

        seen_non_conflict_params.add(q.parameter_id)
        seen_param_texts.add(dedupe_key)
        final_questions.append(
            Question(
                parameter_id=q.parameter_id,
                text=cleaned_text,
                priority=param_priorities[q.parameter_id],
            )
        )

    # Ensure every Conflict and every omitted Blocker/Important/Optional finding is covered
    for finding in representative:
        if finding.status == "Conflict":
            key = _conflict_identity(finding)
            if key in covered_conflict_keys:
                continue
            text = _build_template_question_text(finding, eligible_param_map, vague_templates)
            dedupe_key = (finding.parameter_id, _normalize_question_key(text))
            covered_conflict_keys.add(key)
            if dedupe_key not in seen_param_texts:
                seen_param_texts.add(dedupe_key)
                final_questions.append(
                    Question(
                        parameter_id=finding.parameter_id,
                        text=text,
                        priority=finding.priority,
                    )
                )
        elif finding.parameter_id not in seen_non_conflict_params:
            text = _build_template_question_text(finding, eligible_param_map, vague_templates)
            dedupe_key = (finding.parameter_id, _normalize_question_key(text))
            seen_non_conflict_params.add(finding.parameter_id)
            if dedupe_key not in seen_param_texts:
                seen_param_texts.add(dedupe_key)
                final_questions.append(
                    Question(
                        parameter_id=finding.parameter_id,
                        text=text,
                        priority=finding.priority,
                    )
                )

    final_questions.sort(key=lambda q: _PRIORITY_ORDER[q.priority])
    return final_questions, warnings
