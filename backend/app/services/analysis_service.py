"""Orchestrator for BriefReady's seven-stage sequential analysis pipeline."""

from __future__ import annotations

from app.pipeline.brief_generator import generate_brief
from app.pipeline.classifier import classify_request
from app.pipeline.extractor import extract_statements
from app.pipeline.parameter_selector import is_supported_project_type, select_parameters
from app.pipeline.question_generator import generate_questions
from app.pipeline.status_labeler import label_statuses
from app.pipeline.validator import find_quote_offsets, validate_findings
from app.schemas.analysis import AnalysisResult, ClientAnswer, Evidence, Finding
from app.services.llm_client import LLMClient


def _tag_source_evidence(
    findings: list[Finding],
    source_type: str,
    source_id: str,
    source_text: str,
) -> list[Finding]:
    """Attach source-verified Evidence from the exact text that produced `findings`."""
    tagged: list[Finding] = []
    for finding in findings:
        if finding.status in ("Confirmed", "Unclear") and finding.quote:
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
    """Execute all seven stages in fixed sequential order."""
    client = llm_client or LLMClient()
    answers = list(client_answers or [])
    prev_findings = list(previous_findings or [])
    warnings: list[str] = []

    # Stage 1 — Classifier (LLM) on original request text only
    classification, stage1_warnings = await classify_request(text, client)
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

    # Stage 3 — Extractor (LLM) on original request text
    statements, stage3_warnings = await extract_statements(
        text,
        parameter_specs,
        client,
    )
    warnings.extend(stage3_warnings)

    # Stage 4 — Status Labeler (LLM) on original request text
    orig_raw_findings, stage4_warnings = await label_statuses(
        text,
        statements,
        parameter_specs,
        client,
    )
    warnings.extend(stage4_warnings)

    all_raw_findings = _tag_source_evidence(
        orig_raw_findings,
        source_type="original_request",
        source_id="original_request",
        source_text=text,
    )

    # Evaluate each structured ClientAnswer independently against its own exact text
    for ans in answers:
        if not ans.text or not ans.text.strip():
            continue
        ans_specs = [s for s in parameter_specs if s.id == ans.parameter_id] or parameter_specs
        ans_statements, ans_s3_warnings = await extract_statements(
            ans.text,
            ans_specs,
            client,
        )
        warnings.extend(ans_s3_warnings)

        ans_findings, ans_s4_warnings = await label_statuses(
            ans.text,
            ans_statements,
            ans_specs,
            client,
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
        text,
        all_raw_findings,
        parameter_specs,
        warnings,
        client_answers=answers,
        previous_findings=prev_findings,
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
