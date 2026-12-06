"""Orchestrator for BriefReady's seven-stage sequential analysis pipeline."""

from __future__ import annotations

import logging

from app.pipeline.brief_generator import generate_brief
from app.pipeline.classifier import classify_request
from app.pipeline.extractor import extract_statements
from app.pipeline.parameter_selector import select_parameters
from app.pipeline.question_generator import generate_questions
from app.pipeline.status_labeler import label_statuses
from app.pipeline.validator import validate_findings
from app.schemas.analysis import AnalysisResult
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)

_UNSUPPORTED_SCOPE_WARNING = (
    "Request is outside the supported MVP scope (Software & Technology -> Website) "
    "or classification confidence is too low."
)


def _merge_client_answers(original_text: str, client_answers: dict[str, str] | None) -> str:
    """Build working text with client answers without mutating `original_text`."""
    if not client_answers:
        return original_text

    non_empty = [
        f"{param_id}: {answer.strip()}"
        for param_id, answer in client_answers.items()
        if answer and answer.strip()
    ]
    if not non_empty:
        return original_text

    clarifications = "\n".join(non_empty)
    return f"{original_text.rstrip()}\n\n[Client Clarification Answers]\n{clarifications}"


def _dedupe_warnings(raw_warnings: list[str]) -> list[str]:
    """Strip, drop blank entries, and deduplicate warnings while preserving order."""
    cleaned = [warning.strip() for warning in raw_warnings if warning and warning.strip()]
    return list(dict.fromkeys(cleaned))


async def analyze_project_request(
    text: str,
    client_answers: dict[str, str] | None = None,
    llm_client: LLMClient | None = None,
) -> AnalysisResult:
    """Execute all seven stages in fixed sequential order."""
    if not text or not text.strip():
        raise ValueError("Project request text must not be empty.")

    original_text = text
    client = llm_client or LLMClient()
    analysis_text = _merge_client_answers(original_text, client_answers)
    warnings: list[str] = []

    logger.info(
        "Starting analysis pipeline (text_chars=%d, client_answers_count=%d)",
        len(original_text),
        len(client_answers or {}),
    )

    # Stage 1 — Classifier (LLM)
    classification, stage1_warnings = await classify_request(analysis_text, client)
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

    # Stage 3 — Extractor (LLM)
    statements, stage3_warnings = await extract_statements(
        analysis_text,
        parameter_specs,
        client,
    )
    warnings.extend(stage3_warnings)

    # Stage 4 — Status Labeler (LLM)
    raw_findings, stage4_warnings = await label_statuses(
        analysis_text,
        statements,
        parameter_specs,
        client,
    )
    warnings.extend(stage4_warnings)

    # Stage 5 — Validator (Ordinary Python)
    validated_findings, stage5_warnings = validate_findings(
        analysis_text,
        raw_findings,
        parameter_specs,
        warnings,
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
