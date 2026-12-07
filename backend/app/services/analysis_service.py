"""Orchestrator for BriefReady's seven-stage sequential analysis pipeline."""

from __future__ import annotations

import logging

from app.pipeline.brief_generator import generate_brief
from app.pipeline.classifier import classify_request
from app.pipeline.extractor import extract_statements
from app.pipeline.parameter_selector import select_parameters
from app.pipeline.question_generator import generate_questions
from app.pipeline.status_labeler import label_statuses
from app.pipeline.validator import find_quote_offsets, validate_findings
from app.schemas.analysis import AnalysisResult, ClientAnswer, Evidence, Finding
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)

_UNSUPPORTED_SCOPE_WARNING = (
    "Request is outside the supported MVP scope (Software & Technology -> Website) "
    "or classification confidence is too low."
)


def _dedupe_warnings(raw_warnings: list[str]) -> list[str]:
    """Strip, drop blank entries, and deduplicate warnings while preserving order."""
    cleaned = [warning.strip() for warning in raw_warnings if warning and warning.strip()]
    return list(dict.fromkeys(cleaned))


def _tag_source_evidence(
    findings: list[Finding],
    source_type: str,
    source_id: str,
    source_text: str,
) -> list[Finding]:
    """Ensure source-verified Evidence from the exact text that produced `findings`."""
    tagged: list[Finding] = []
    for finding in findings:
        if finding.status in ("Confirmed", "Unclear") and not finding.evidence and finding.quote:
            located = find_quote_offsets(finding.quote, source_text)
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
        tagged.append(finding)
    return tagged


async def analyze_project_request(
    text: str,
    client_answers: list[ClientAnswer] | None = None,
    previous_findings: list[Finding] | None = None,
    llm_client: LLMClient | None = None,
) -> AnalysisResult:
    """Execute all seven stages in fixed sequential order with separated evidence sources."""
    if not text or not text.strip():
        raise ValueError("Project request text must not be empty.")

    original_text = text
    client = llm_client or LLMClient()
    answers = list(client_answers or [])
    prev_findings = list(previous_findings or [])
    warnings: list[str] = []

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
        if ans.parameter_id not in spec_by_id:
            warnings.append(
                f"Ignored client_answer '{ans.answer_id}' for unknown parameter_id '{ans.parameter_id}'."
            )
            continue

        ans_specs = [spec_by_id[ans.parameter_id]]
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
            previous_findings=prev_findings,
        )
        warnings.extend(ans_s4_warnings)

        all_raw_findings.extend(
            _tag_source_evidence(
                ans_findings,
                source_type="client_answer",
                source_id=ans.answer_id,
                source_text=ans.text,
            )
        )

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
