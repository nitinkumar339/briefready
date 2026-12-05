"""Stage 4 — Status Labeler (LLM) with retry-once and downgrade-to-Unclear fallback."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

from app.pipeline.extractor import ExtractedStatement
from app.pipeline.parameter_selector import ParameterSpec
from app.prompts.stage_prompts import build_status_labeler_prompt
from app.schemas.analysis import Finding, PriorityLevel
from app.services.llm_client import LLMClient, LLMInvalidResponseError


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


async def label_statuses(
    text: str,
    statements: list[ExtractedStatement],
    parameter_specs: list[ParameterSpec],
    llm_client: LLMClient,
) -> tuple[list[Finding], list[str]]:
    """Assign Confirmed, Unclear, or Missing with retry-once and Unclear downgrade fallback."""
    warnings: list[str] = []
    param_map = {p.id: p for p in parameter_specs}
    applicable_payload = [
        {"id": p.id, "label": p.label, "default_priority": p.default_priority, "applicability": p.applicability}
        for p in parameter_specs
        if p.applicability == "Applicable"
    ]
    extracted_payload = [s.model_dump() for s in statements]
    prompt = build_status_labeler_prompt(text, extracted_payload, applicable_payload)

    for attempt in range(2):
        try:
            output = await llm_client.generate_json(prompt, StatusLabelerOutput)
            findings: list[Finding] = []
            for draft in output.findings:
                spec = param_map.get(draft.parameter_id)
                findings.append(
                    Finding(
                        parameter_id=draft.parameter_id,
                        label=spec.label if spec else draft.label,
                        status=draft.status,
                        quote=draft.quote,
                        quote_start=draft.quote_start,
                        quote_end=draft.quote_end,
                        reason=draft.reason,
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
            for stmt in statements:
                spec = param_map.get(stmt.parameter_id)
                downgraded.append(
                    Finding(
                        parameter_id=stmt.parameter_id,
                        label=spec.label if spec else stmt.parameter_id.replace("_", " ").title(),
                        status="Unclear",
                        quote=stmt.quote,
                        quote_start=stmt.quote_start,
                        quote_end=stmt.quote_end,
                        reason=stmt.summary or "Downgraded to Unclear because status labeling failed validation.",
                        priority=spec.default_priority if spec else "Important",
                        applicability=spec.applicability if spec else "Undetermined",
                    )
                )
            return downgraded, warnings

    return [], warnings
