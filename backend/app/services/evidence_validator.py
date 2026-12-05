"""Deterministic evidence validation service (Phase 0 placeholder).

Verifies that every `confirmed` and `unclear` item cites an exact phrase
present in the original `project_request`, and ensures `project_brief`
never silently promotes assumptions into confirmed requirements.
"""

from app.schemas.analysis import AnalyzeResponse


def validate_evidence(project_request: str, analysis: AnalyzeResponse) -> AnalyzeResponse:
    """Validate evidence phrases and enforce 'To be confirmed' defaults."""
    raise NotImplementedError("Deterministic evidence validation is scheduled for a later phase.")
