"""Orchestrator for BriefReady's seven-stage sequential analysis pipeline."""

from __future__ import annotations

import logging

import httpx

from app.core.config import settings
from app.pipeline.brief_generator import generate_brief
from app.pipeline.classifier import classify_request
from app.pipeline.extractor import extract_statements
from app.pipeline.parameter_selector import ParameterSpec, select_parameters
from app.pipeline.question_generator import generate_questions
from app.pipeline.status_labeler import label_statuses
from app.pipeline.validator import validate_findings
from app.schemas.analysis import (
    AnalysisResult,
    AnalyzeRequest,
    ClientAnswer,
    Evidence,
    Finding,
)
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)

_OFFSET_HINT_TOLERANCE = 3

_UNSUPPORTED_SCOPE_WARNING = (
    "Request is outside the supported MVP scope (Software & Technology -> Website) "
    "or classification confidence is too low."
)


def _dedupe_warnings(raw_warnings: list[str]) -> list[str]:
    """Strip, drop blank entries, and deduplicate warnings while preserving order."""
    cleaned = [warning.strip() for warning in raw_warnings if warning and warning.strip()]
    return list(dict.fromkeys(cleaned))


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


def _ground_quote_in_source(
    quote: str | None,
    source_text: str,
    hint_start: int | None = None,
    hint_end: int | None = None,
) -> tuple[str, int, int] | None:
    """Verify `quote` against `source_text`, using offset hints to resolve repeats safely."""
    if not source_text or not quote or not quote.strip():
        return None

    exact_candidate = quote.strip()
    stripped_candidate = exact_candidate.strip("\"'")
    if not stripped_candidate:
        return None

    spans = _find_all_occurrences(exact_candidate, source_text, case_sensitive=True)
    matched_len = len(exact_candidate)

    if not spans and stripped_candidate != exact_candidate:
        spans = _find_all_occurrences(stripped_candidate, source_text, case_sensitive=True)
        matched_len = len(stripped_candidate)

    if not spans:
        spans = _find_all_occurrences(exact_candidate, source_text, case_sensitive=False)
        matched_len = len(exact_candidate)

    if not spans and stripped_candidate != exact_candidate:
        spans = _find_all_occurrences(stripped_candidate, source_text, case_sensitive=False)
        matched_len = len(stripped_candidate)

    if not spans:
        return None

    if len(spans) == 1:
        start, end = spans[0]
        return source_text[start:end], start, end

    if hint_start is None or hint_start < 0 or hint_start >= len(source_text):
        return None

    if hint_end is not None:
        if (
            hint_end <= hint_start
            or hint_end > len(source_text) + _OFFSET_HINT_TOLERANCE
            or abs((hint_end - hint_start) - matched_len) > _OFFSET_HINT_TOLERANCE
        ):
            return None
        if (hint_start, hint_end) in spans:
            return source_text[hint_start:hint_end], hint_start, hint_end

    close_spans = [
        (start, end)
        for start, end in spans
        if abs(start - hint_start) <= _OFFSET_HINT_TOLERANCE
        and (hint_end is None or abs(end - hint_end) <= _OFFSET_HINT_TOLERANCE)
    ]
    if len(close_spans) == 1:
        start, end = close_spans[0]
        return source_text[start:end], start, end

    return None


def _tag_source_evidence(
    findings: list[Finding],
    source_type: str,
    source_id: str,
    source_text: str,
) -> list[Finding]:
    """Ensure source-verified Evidence from the exact text that produced `findings`.

    - Preserves foreign-source evidence without relabeling it to `(source_type, source_id)`.
    - Verifies and deduplicates evidence belonging to `(source_type, source_id)`.
    - Never attaches unverified quotes or guesses ambiguous repeated phrases.
    """
    tagged: list[Finding] = []
    for finding in findings:
        if finding.status == "Missing":
            if finding.evidence or finding.quote or finding.quote_start is not None or finding.quote_end is not None:
                finding = finding.model_copy(
                    update={
                        "evidence": [],
                        "quote": None,
                        "quote_start": None,
                        "quote_end": None,
                    }
                )
            tagged.append(finding)
            continue

        if finding.status not in ("Confirmed", "Unclear"):
            tagged.append(finding)
            continue

        if finding.evidence:
            verified_evidence: list[Evidence] = []
            seen_keys: set[tuple[str, str, int, int]] = set()
            for ev in finding.evidence:
                if ev.source == source_type and ev.source_id == source_id:
                    grounded = _ground_quote_in_source(
                        ev.quote,
                        source_text,
                        hint_start=ev.quote_start,
                        hint_end=ev.quote_end,
                    )
                    if grounded is None:
                        continue
                    matched, start, end = grounded
                    normalized_ev = Evidence(
                        source=ev.source,
                        source_id=ev.source_id,
                        quote=matched,
                        quote_start=start,
                        quote_end=end,
                    )
                else:
                    # Keep evidence attributed to another source intact without relabeling
                    normalized_ev = ev

                key = (
                    normalized_ev.source,
                    normalized_ev.source_id,
                    normalized_ev.quote_start,
                    normalized_ev.quote_end,
                )
                if key not in seen_keys:
                    seen_keys.add(key)
                    verified_evidence.append(normalized_ev)

            if verified_evidence:
                first_ev = verified_evidence[0]
                second_ev = verified_evidence[1] if len(verified_evidence) >= 2 else None
                finding = finding.model_copy(
                    update={
                        "evidence": verified_evidence,
                        "quote": first_ev.quote,
                        "quote_start": first_ev.quote_start,
                        "quote_end": first_ev.quote_end,
                        "quote_2": second_ev.quote if second_ev else None,
                        "quote_2_start": second_ev.quote_start if second_ev else None,
                        "quote_2_end": second_ev.quote_end if second_ev else None,
                    }
                )
            else:
                finding = finding.model_copy(
                    update={
                        "evidence": [],
                        "quote": None,
                        "quote_start": None,
                        "quote_end": None,
                        "quote_2": None,
                        "quote_2_start": None,
                        "quote_2_end": None,
                    }
                )
        elif finding.quote:
            located = _ground_quote_in_source(
                finding.quote,
                source_text,
                hint_start=finding.quote_start,
                hint_end=finding.quote_end,
            )
            if located is not None:
                matched, start, end = located
                finding = finding.model_copy(
                    update={
                        "evidence": [
                            Evidence(
                                source=source_type,  # type: ignore[arg-type]
                                source_id=source_id,
                                quote=matched,
                                quote_start=start,
                                quote_end=end,
                            )
                        ],
                        "quote": matched,
                        "quote_start": start,
                        "quote_end": end,
                    }
                )
            else:
                finding = finding.model_copy(
                    update={
                        "evidence": [],
                        "quote": None,
                        "quote_start": None,
                        "quote_end": None,
                    }
                )

        tagged.append(finding)
    return tagged


def _build_client_answer_fallback_finding(
    ans: ClientAnswer,
    spec: ParameterSpec,
) -> Finding:
    """Create a conservative Unclear finding preserving exact verified client-answer evidence."""
    cleaned = ans.text.strip()
    start = ans.text.find(cleaned)
    end = start + len(cleaned)
    ev = Evidence(
        source="client_answer",
        source_id=ans.answer_id,
        quote=cleaned,
        quote_start=start,
        quote_end=end,
    )
    return Finding(
        parameter_id=ans.parameter_id,
        label=spec.label,
        status="Unclear",
        evidence=[ev],
        quote=cleaned,
        quote_start=start,
        quote_end=end,
        reason=(
            f"Client answer '{ans.answer_id}' was recorded for {spec.label} "
            "and requires clarification or deterministic rule evaluation."
        ),
        priority=spec.default_priority,
        applicability=spec.applicability,
        vague_term=None,
    )


async def analyze_project_request(
    text: str,
    client_answers: list[ClientAnswer] | None = None,
    previous_findings: list[Finding] | None = None,
    llm_client: LLMClient | None = None,
) -> AnalysisResult:
    """Execute all seven stages in fixed sequential order with separated evidence sources."""
    if not text or not text.strip():
        raise ValueError("Project request text must not be empty.")

    raw_answers = list(client_answers or [])
    raw_total_chars = sum(
        len(ans.text) for ans in raw_answers if isinstance(ans.text, str)
    )
    if raw_total_chars > settings.max_total_client_answer_chars:
        raise ValueError(
            f"Combined client_answers text must not exceed {settings.max_total_client_answer_chars} characters."
        )

    raw_prev = list(previous_findings or [])
    AnalyzeRequest.model_validate(
        {
            "text": text,
            "client_answers": [
                ans.model_dump() if isinstance(ans, ClientAnswer) else ans
                for ans in raw_answers
            ],
            "previous_findings": raw_prev,
        }
    )

    original_text = text
    answers = raw_answers
    prev_findings = raw_prev
    warnings: list[str] = []

    managed_http_client: httpx.AsyncClient | None = None
    if llm_client is not None:
        client = llm_client
    else:
        client = LLMClient()
        if (
            isinstance(LLMClient, type)
            and isinstance(client, LLMClient)
            and hasattr(client, "_http_client")
            and client._http_client is None
        ):
            managed_http_client = httpx.AsyncClient(timeout=client.timeout)
            client._http_client = managed_http_client

    try:
        logger.info(
            "Starting analysis pipeline (text_chars=%d, client_answers_count=%d, previous_findings_count=%d)",
            len(original_text),
            len(answers),
            len(prev_findings),
        )

        # Stage 1 — Classifier (LLM) on original request text only
        classification, stage1_warnings = await classify_request(original_text, client)
        warnings.extend(stage1_warnings)

        # Stage 2 — Parameter Selector (Rules)
        parameter_specs = select_parameters(
            classification.project_type,
            classification.confidence,
        )
        applicable_specs = [
            spec for spec in parameter_specs if spec.applicability == "Applicable"
        ]

        if not applicable_specs:
            warnings.append(_UNSUPPORTED_SCOPE_WARNING)
            deduped_warnings = _dedupe_warnings(warnings)
            logger.info(
                "Analysis completed as unsupported scope (confidence=%.2f, warnings=%d)",
                classification.confidence,
                len(deduped_warnings),
            )
            brief = generate_brief(None, [])
            return AnalysisResult(
                project_type=classification.project_type,
                classification_confidence=classification.confidence,
                findings=[],
                questions=[],
                brief=brief,
                warnings=deduped_warnings,
            )

        # Stage 3 — Extractor (LLM) on original request text
        statements, stage3_warnings = await extract_statements(
            original_text,
            parameter_specs,
            client,
            source="original_request",
            source_id="original_request",
        )
        warnings.extend(stage3_warnings)

        # Stage 4 — Status Labeler (LLM) on original request text
        orig_raw_findings, stage4_warnings = await label_statuses(
            original_text,
            statements,
            parameter_specs,
            client,
            source="original_request",
            source_id="original_request",
            previous_findings=prev_findings or None,
        )
        warnings.extend(stage4_warnings)

        all_raw_findings = _tag_source_evidence(
            orig_raw_findings,
            source_type="original_request",
            source_id="original_request",
            source_text=original_text,
        )

        # Evaluate each structured ClientAnswer independently against its own exact text
        spec_by_id = {spec.id: spec for spec in parameter_specs}
        for ans in answers:
            if not ans.text or not ans.text.strip():
                continue
            target_spec = spec_by_id.get(ans.parameter_id)
            if target_spec is None:
                warnings.append(
                    f"Ignored client_answer '{ans.answer_id}' for unknown parameter_id '{ans.parameter_id}'."
                )
                continue
            if target_spec.applicability != "Applicable":
                warnings.append(
                    f"Ignored client_answer '{ans.answer_id}' for non-applicable parameter_id '{ans.parameter_id}'."
                )
                continue

            ans_specs = [target_spec]
            ans_prev_findings = [
                f for f in prev_findings if f.parameter_id == ans.parameter_id
            ]

            ans_statements, ans_s3_warnings = await extract_statements(
                ans.text,
                ans_specs,
                client,
                source="client_answer",
                source_id=ans.answer_id,
            )
            warnings.extend(ans_s3_warnings)

            ans_findings, ans_s4_warnings = await label_statuses(
                ans.text,
                ans_statements,
                ans_specs,
                client,
                source="client_answer",
                source_id=ans.answer_id,
                previous_findings=ans_prev_findings,
            )
            warnings.extend(ans_s4_warnings)

            tagged_ans_findings = _tag_source_evidence(
                ans_findings,
                source_type="client_answer",
                source_id=ans.answer_id,
                source_text=ans.text,
            )
            has_verified_client_ev = any(
                f.status in ("Confirmed", "Unclear")
                and any(
                    ev.source == "client_answer" and ev.source_id == ans.answer_id
                    for ev in f.evidence
                )
                for f in tagged_ans_findings
            )
            if not has_verified_client_ev:
                tagged_ans_findings.append(
                    _build_client_answer_fallback_finding(ans, target_spec)
                )
            all_raw_findings.extend(tagged_ans_findings)

        # Stage 5 — Validator (Ordinary Python)
        validated_findings, stage5_warnings = validate_findings(
            original_text,
            all_raw_findings,
            parameter_specs,
            warnings,
            client_answers=answers,
            previous_findings=prev_findings,
        )
        warnings = list(stage5_warnings)

        # Stage 6 — Question Generator (LLM)
        questions, stage6_warnings = await generate_questions(
            validated_findings,
            parameter_specs,
            client,
        )
        warnings.extend(stage6_warnings)

        # Stage 7 — Brief Generator (Ordinary Python)
        brief = generate_brief(
            classification.project_type,
            validated_findings,
        )

        deduped_warnings = _dedupe_warnings(warnings)
        logger.info(
            "Completed analysis pipeline (findings=%d, questions=%d, warnings=%d)",
            len(validated_findings),
            len(questions),
            len(deduped_warnings),
        )

        return AnalysisResult(
            project_type=classification.project_type,
            classification_confidence=classification.confidence,
            findings=validated_findings,
            questions=questions,
            brief=brief,
            warnings=deduped_warnings,
        )
    finally:
        if managed_http_client is not None:
            await managed_http_client.aclose()
