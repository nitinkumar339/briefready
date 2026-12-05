"""Stage 6 — Question Generator (LLM with deterministic template fallback)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.knowledge_base import load_kb_file
from app.pipeline.parameter_selector import ParameterSpec
from app.prompts.stage_prompts import build_question_generator_prompt
from app.schemas.analysis import Finding, PriorityLevel, Question
from app.services.llm_client import LLMClient, LLMInvalidResponseError

_PRIORITY_ORDER: dict[PriorityLevel, int] = {"Blocker": 0, "Important": 1, "Optional": 2}


class QuestionGeneratorOutput(BaseModel):
    """Structured output schema for Stage 6."""

    questions: list[Question] = Field(default_factory=list)


def _vague_question_map() -> dict[str, str]:
    kb = load_kb_file("vague_terms.json")
    return {
        str(entry["term"]).lower(): str(entry["question_template"])
        for entry in kb.get("vague_terms", [])
        if entry.get("term") and entry.get("question_template")
    }


def _fallback_questions(
    gap_findings: list[Finding],
    param_map: dict[str, ParameterSpec],
) -> list[Question]:
    """Generate deterministic questions from KB templates when LLM output is unavailable."""
    vague_templates = _vague_question_map()
    seen: set[str] = set()
    questions: list[Question] = []

    for finding in gap_findings:
        if finding.parameter_id in seen:
            continue
        seen.add(finding.parameter_id)

        if finding.vague_term and finding.vague_term.lower() in vague_templates:
            text = vague_templates[finding.vague_term.lower()]
        elif finding.status == "Conflict":
            text = (
                f"There appears to be a conflict regarding {finding.label} "
                f"('{finding.quote}' vs '{finding.quote_2}'). Which requirement should apply?"
            )
        elif finding.parameter_id in param_map:
            text = param_map[finding.parameter_id].question_template
        else:
            text = f"Could you clarify the requirements for {finding.label}?"

        questions.append(
            Question(
                parameter_id=finding.parameter_id,
                text=text,
                priority=finding.priority,
            )
        )

    questions.sort(key=lambda q: _PRIORITY_ORDER[q.priority])
    return questions


async def generate_questions(
    validated_findings: list[Finding],
    parameter_specs: list[ParameterSpec],
    llm_client: LLMClient,
) -> tuple[list[Question], list[str]]:
    """Generate prioritized, non-duplicate clarification questions."""
    warnings: list[str] = []
    gap_findings = [
        f
        for f in validated_findings
        if f.status in ("Unclear", "Missing", "Conflict")
    ]
    if not gap_findings:
        return [], warnings

    param_map = {p.id: p for p in parameter_specs}
    templates = {
        f.parameter_id: param_map[f.parameter_id].question_template
        for f in gap_findings
        if f.parameter_id in param_map
    }
    findings_payload = [f.model_dump() for f in gap_findings]
    prompt = build_question_generator_prompt(findings_payload, templates)

    try:
        output = await llm_client.generate_json(prompt, QuestionGeneratorOutput)
    except LLMInvalidResponseError:
        warnings.append(
            "Question generation output could not be parsed; used knowledge-base question templates."
        )
        return _fallback_questions(gap_findings, param_map), warnings

    # Deduplicate by parameter_id and enforce priority ordering
    deduped: list[Question] = []
    seen_params: set[str] = set()
    gap_param_priority = {f.parameter_id: f.priority for f in gap_findings}

    for q in output.questions:
        if not q.text.strip() or q.parameter_id in seen_params:
            continue
        if q.parameter_id not in gap_param_priority:
            continue
        seen_params.add(q.parameter_id)
        deduped.append(
            Question(
                parameter_id=q.parameter_id,
                text=q.text.strip(),
                priority=gap_param_priority[q.parameter_id],
            )
        )

    # Ensure any Blocker/Conflict gap without an LLM question still gets a template question
    for finding in gap_findings:
        if finding.parameter_id not in seen_params and finding.priority == "Blocker":
            fallback = _fallback_questions([finding], param_map)
            deduped.extend(fallback)
            seen_params.add(finding.parameter_id)

    deduped.sort(key=lambda q: _PRIORITY_ORDER[q.priority])
    return deduped, warnings
