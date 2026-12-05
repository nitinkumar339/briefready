"""Stage 1 — Classifier (LLM)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.prompts.stage_prompts import build_classifier_prompt
from app.services.llm_client import LLMClient, LLMInvalidResponseError


class ClassificationOutput(BaseModel):
    """Structured output schema for Stage 1 classification."""

    domain: str | None = None
    project_type: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = ""


async def classify_request(
    text: str,
    llm_client: LLMClient,
) -> tuple[ClassificationOutput, list[str]]:
    """Classify the domain and project type of `text`."""
    warnings: list[str] = []
    prompt = build_classifier_prompt(text)
    try:
        result = await llm_client.generate_json(prompt, ClassificationOutput)
        return result, warnings
    except LLMInvalidResponseError:
        warnings.append(
            "Classification output could not be parsed; project type marked undetermined."
        )
        return (
            ClassificationOutput(
                domain=None,
                project_type=None,
                confidence=0.0,
                rationale="Classification output failed schema validation.",
            ),
            warnings,
        )
