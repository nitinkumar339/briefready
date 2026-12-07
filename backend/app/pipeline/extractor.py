"""Stage 3 — Extractor (LLM) with retry-once and safe fallback."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.pipeline.parameter_selector import ParameterSpec
from app.prompts.stage_prompts import build_extractor_prompt
from app.schemas.analysis import EvidenceSource
from app.services.llm_client import LLMClient, LLMInvalidResponseError


class ExtractedStatement(BaseModel):
    """Single extracted requirement statement with verbatim quote and source metadata."""

    parameter_id: str
    quote: str
    quote_start: int | None = None
    quote_end: int | None = None
    summary: str = ""
    source: EvidenceSource = "original_request"
    source_id: str = "original_request"


class ExtractionOutput(BaseModel):
    """Structured output schema for Stage 3 extraction."""

    statements: list[ExtractedStatement] = Field(default_factory=list)


async def extract_statements(
    text: str,
    parameter_specs: list[ParameterSpec],
    llm_client: LLMClient,
    *,
    source: EvidenceSource = "original_request",
    source_id: str = "original_request",
) -> tuple[list[ExtractedStatement], list[str]]:
    """Extract requirement statements with 1 automatic retry on parse/validation failure."""
    warnings: list[str] = []
    param_ids = [p.id for p in parameter_specs]
    prompt = build_extractor_prompt(text, param_ids, source=source)

    for attempt in range(2):
        try:
            output = await llm_client.generate_json(prompt, ExtractionOutput)
            tagged = [
                stmt.model_copy(update={"source": source, "source_id": source_id})
                for stmt in output.statements
            ]
            return tagged, warnings
        except LLMInvalidResponseError:
            if attempt == 0:
                continue
            warnings.append(
                "Extraction stage failed validation after retry; proceeding with deterministic gap analysis."
            )
            return [], warnings

    return [], warnings
