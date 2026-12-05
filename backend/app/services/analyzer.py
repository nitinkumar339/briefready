"""Analysis orchestration service combining Qwen extraction and deterministic validation."""

from __future__ import annotations

from pydantic import ValidationError

from app.schemas.analysis import AnalyzeResponse
from app.services.evidence_validator import validate_evidence
from app.services.qwen_client import QwenClient, QwenInvalidResponseError


async def run_analysis(
    project_request: str,
    client: QwenClient | None = None,
) -> AnalyzeResponse:
    """Orchestrate Qwen extraction, Pydantic validation, and evidence verification."""
    qwen_client = client or QwenClient()
    raw_output = await qwen_client.analyze_request(project_request)

    try:
        parsed_response = AnalyzeResponse.model_validate(raw_output)
    except ValidationError as exc:
        raise QwenInvalidResponseError(
            "Model output did not match the required analysis schema."
        ) from exc

    return validate_evidence(project_request, parsed_response)
