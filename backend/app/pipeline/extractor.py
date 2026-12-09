"""Stage 3 — Extractor (LLM) with parameter filtering, quote grounding, and safe fallback."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.pipeline.parameter_selector import ParameterSpec
from app.prompts.stage_prompts import build_extractor_prompt
from app.schemas.analysis import EvidenceSource
from app.services.llm_client import LLMClient, LLMInvalidResponseError

_OFFSET_HINT_TOLERANCE = 3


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


def _find_all_occurrences(
    needle: str,
    haystack: str,
    *,
    case_sensitive: bool,
) -> list[tuple[int, int]]:
    """Return all `(start, end)` spans where `needle` occurs in `haystack`."""
    if not needle:
        return []

    src = haystack if case_sensitive else haystack.lower()
    sub = needle if case_sensitive else needle.lower()
    spans: list[tuple[int, int]] = []
    pos = 0
    step = len(sub)

    while pos <= len(src) - step:
        idx = src.find(sub, pos)
        if idx == -1:
            break
        spans.append((idx, idx + step))
        pos = idx + 1

    return spans


def _resolve_statement_quote_with_reason(
    text: str,
    raw_quote: str,
    hint_start: int | None,
    hint_end: int | None,
) -> tuple[tuple[str, int, int] | None, str | None]:
    """Deterministically ground `raw_quote` against `text`, returning `(match, error_reason)`.

    - Preserves exact original text from `text`.
    - Computes offsets deterministically when the quote occurs uniquely in `text`.
    - Rejects missing quotes (`quote_not_found`) and duplicate quotes without reliable
      offset hints (`ambiguous_duplicate_quote`) rather than guessing.
    """
    if not raw_quote or not raw_quote.strip():
        return None, "missing"

    exact_candidate = raw_quote.strip()
    stripped_candidate = exact_candidate.strip("\"'")
    if not stripped_candidate:
        return None, "missing"

    spans = _find_all_occurrences(exact_candidate, text, case_sensitive=True)
    matched_len = len(exact_candidate)

    if not spans and stripped_candidate != exact_candidate:
        spans = _find_all_occurrences(stripped_candidate, text, case_sensitive=True)
        matched_len = len(stripped_candidate)

    if not spans:
        spans = _find_all_occurrences(exact_candidate, text, case_sensitive=False)
        matched_len = len(exact_candidate)

    if not spans and stripped_candidate != exact_candidate:
        spans = _find_all_occurrences(stripped_candidate, text, case_sensitive=False)
        matched_len = len(stripped_candidate)

    if not spans:
        return None, "missing"

    if len(spans) == 1:
        start, end = spans[0]
        return (text[start:end], start, end), None

    # Repeated phrase: require an exact or uniquely tight reliable offset hint
    if hint_start is None or hint_start < 0 or hint_start >= len(text):
        return None, "duplicate"

    if hint_end is not None:
        if hint_end <= hint_start or hint_end > len(text) + _OFFSET_HINT_TOLERANCE:
            return None, "duplicate"
        if abs((hint_end - hint_start) - matched_len) > _OFFSET_HINT_TOLERANCE:
            return None, "duplicate"
        if (hint_start, hint_end) in spans:
            return (text[hint_start:hint_end], hint_start, hint_end), None

    close_spans = [
        (start, end)
        for start, end in spans
        if abs(start - hint_start) <= _OFFSET_HINT_TOLERANCE
        and (hint_end is None or abs(end - hint_end) <= _OFFSET_HINT_TOLERANCE)
    ]
    if len(close_spans) == 1:
        start, end = close_spans[0]
        return (text[start:end], start, end), None

    return None, "duplicate"


def _ground_statement_quote(
    text: str,
    raw_quote: str,
    hint_start: int | None,
    hint_end: int | None,
) -> tuple[str, int, int] | None:
    """Ground an extracted quote against `text` and return `(verbatim_slice, start, end)`."""
    grounded, _ = _resolve_statement_quote_with_reason(
        text, raw_quote, hint_start, hint_end
    )
    return grounded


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
    if not text or not text.strip():
        return [], warnings

    eligible_specs = [p for p in parameter_specs if p.applicability != "Not Applicable"]
    if not eligible_specs:
        return [], warnings

    param_ids = [p.id for p in eligible_specs]
    allowed_ids = set(param_ids)
    prompt = build_extractor_prompt(text, param_ids, source=source)

    for attempt in range(2):
        try:
            output = await llm_client.generate_json(prompt, ExtractionOutput)
            grounded_statements: list[ExtractedStatement] = []
            seen_keys: set[tuple[str, int, int]] = set()
            rejected_param_warned = False
            rejected_quote_warned = False

            for stmt in output.statements:
                if stmt.parameter_id not in allowed_ids:
                    if not rejected_param_warned:
                        warnings.append(
                            f"Ignored extracted statement for unsupported or unrequested parameter_id '{stmt.parameter_id}'."
                        )
                        rejected_param_warned = True
                    continue

                grounded, err_kind = _resolve_statement_quote_with_reason(
                    text,
                    stmt.quote,
                    stmt.quote_start,
                    stmt.quote_end,
                )
                if grounded is None:
                    if not rejected_quote_warned:
                        reason_tag = "duplicate" if err_kind == "duplicate" else "missing"
                        warnings.append(
                            f"Dropped ungrounded or ambiguous ({reason_tag}) extracted quote for '{stmt.parameter_id}'."
                        )
                        rejected_quote_warned = True
                    continue

                matched_slice, start, end = grounded
                dedupe_key = (stmt.parameter_id, start, end)
                if dedupe_key in seen_keys:
                    continue
                seen_keys.add(dedupe_key)

                grounded_statements.append(
                    stmt.model_copy(
                        update={
                            "quote": matched_slice,
                            "quote_start": start,
                            "quote_end": end,
                            "source": source,
                            "source_id": source_id,
                        }
                    )
                )

            return grounded_statements, warnings
        except LLMInvalidResponseError:
            if attempt == 0:
                continue
            warnings.append(
                "Extraction stage failed validation after retry; proceeding with deterministic gap analysis."
            )
            return [], warnings

    return [], warnings
