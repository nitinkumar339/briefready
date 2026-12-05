"""Orchestrator for BriefReady's seven-stage sequential analysis pipeline."""

from __future__ import annotations

from app.pipeline.brief_generator import generate_brief
from app.pipeline.classifier import classify_request
from app.pipeline.extractor import extract_statements
from app.pipeline.parameter_selector import is_supported_project_type, select_parameters
from app.pipeline.question_generator import generate_questions
from app.pipeline.status_labeler import label_statuses
from app.pipeline.validator import validate_findings
from app.schemas.analysis import AnalysisResult
from app.services.llm_client import LLMClient


def _merge_client_answers(text: str, client_answers: dict[str, str] | None) -> str:
    """Append client clarification answers to the request text for re-analysis."""
    if not client_answers:
        return text

    non_empty = [
        f"{param_id}: {answer.strip()}"
        for param_id, answer in client_answers.items()
        if answer and answer.strip()
    ]
    if not non_empty:
        return text

    clarifications = "\n".join(non_empty)
    return f"{text.strip()}\n\n[Client Clarification Answers]\n{clarifications}"


async def analyze_project_request(
    text: str,
    client_answers: dict[str, str] | None = None,
    llm_client: LLMClient | None = None,
) -> AnalysisResult:
    """Execute all seven stages in fixed sequential order."""
    client = llm_client or LLMClient()
    working_text = _merge_client_answers(text, client_answers)
    warnings: list[str] = []

    # Stage 1 — Classifier (LLM)
    classification, stage1_warnings = await classify_request(working_text, client)
    warnings.extend(stage1_warnings)

    supported = is_supported_project_type(
        classification.project_type,
        classification.confidence,
    )
    if not supported:
        warnings.append(
            "Request is outside the supported MVP scope (Software & Technology -> Website) "
            "or classification confidence is too low."
        )

    # Stage 2 — Parameter Selector (Rules)
    parameter_specs = select_parameters(
        classification.project_type,
        classification.confidence,
    )

    # Stage 3 — Extractor (LLM)
    statements, stage3_warnings = await extract_statements(
        working_text,
        parameter_specs,
        client,
    )
    warnings.extend(stage3_warnings)

    # Stage 4 — Status Labeler (LLM)
    raw_findings, stage4_warnings = await label_statuses(
        working_text,
        statements,
        parameter_specs,
        client,
    )
    warnings.extend(stage4_warnings)

    # Stage 5 — Validator (Ordinary Python)
    validated_findings, stage5_warnings = validate_findings(
        working_text,
        raw_findings,
        parameter_specs,
        warnings,
    )

    # Stage 6 — Question Generator (LLM)
    questions, stage6_warnings = await generate_questions(
        validated_findings,
        parameter_specs,
        client,
    )
    stage5_warnings.extend(stage6_warnings)

    # Stage 7 — Brief Generator (Ordinary Python)
    brief = generate_brief(
        classification.project_type if supported else None,
        validated_findings,
    )

    return AnalysisResult(
        project_type=classification.project_type,
        classification_confidence=classification.confidence,
        findings=validated_findings,
        questions=questions,
        brief=brief,
        warnings=list(dict.fromkeys(stage5_warnings)),
    )
