"""Stage 5 — Deterministic Validator (Ordinary Python).

Enforces all epistemic safety guarantees:
- Verifies quotes against the original input and computes character offsets.
- Rejects unsupported Confirmed and Unclear findings.
- Converts vague quoted requirements into Unclear using vague_terms.json.
- Separates website customer payment gateways from freelancer billing terms.
- Merges duplicate findings for the same parameter.
- Detects conflicting statements using validation_rules.json and generates
  Conflict findings ONLY inside this module.
- Ensures Missing findings never fabricate quotes.
"""

from __future__ import annotations

import re

from app.knowledge_base import load_kb_file
from app.pipeline.parameter_selector import ParameterSpec
from app.schemas.analysis import Finding


def find_quote_offsets(
    quote: str | None,
    original_text: str,
) -> tuple[str, int, int] | None:
    """Locate `quote` in `original_text` and return `(matched_slice, start, end)`.

    Checks exact match first, then case-insensitive match. Returns None if not found.
    """
    if not quote:
        return None

    cleaned = quote.strip().strip("\"'")
    if not cleaned:
        return None

    idx = original_text.find(cleaned)
    if idx != -1:
        end = idx + len(cleaned)
        return original_text[idx:end], idx, end

    lower_idx = original_text.lower().find(cleaned.lower())
    if lower_idx != -1:
        end = lower_idx + len(cleaned)
        return original_text[lower_idx:end], lower_idx, end

    return None


def _detect_vague_term(quote: str) -> tuple[str, str] | None:
    """Check `quote` against vague_terms.json respecting context exceptions."""
    kb = load_kb_file("vague_terms.json")
    lower_quote = quote.lower()

    for entry in kb.get("vague_terms", []):
        term = str(entry.get("term", "")).strip()
        if not term:
            continue

        pattern = rf"\b{re.escape(term.lower())}\b"
        if not re.search(pattern, lower_quote):
            continue

        exceptions = [str(exc).lower() for exc in entry.get("context_exceptions", [])]
        if any(exc in lower_quote for exc in exceptions):
            continue

        return term, str(entry.get("definition", "Vague requirement requires clarification."))

    return None


def _is_freelancer_payment_term(quote: str) -> bool:
    """Return True if quote refers to freelancer billing rather than website checkout."""
    rules = load_kb_file("validation_rules.json")
    sep = rules.get("payment_separation", {})
    lower_q = quote.lower()

    has_freelancer = any(
        phrase.lower() in lower_q for phrase in sep.get("freelancer_billing_phrases", [])
    )
    has_customer_gateway = any(
        phrase.lower() in lower_q for phrase in sep.get("customer_gateway_phrases", [])
    )
    return has_freelancer and not has_customer_gateway


def _find_keyword_span(
    keywords: list[str],
    original_text: str,
) -> tuple[str, int, int] | None:
    """Find the first matching keyword/phrase span in `original_text`."""
    lower_text = original_text.lower()
    for kw in keywords:
        kw_clean = kw.strip().lower()
        if not kw_clean:
            continue
        match = re.search(rf"\b{re.escape(kw_clean)}\b", lower_text)
        if match:
            start, end = match.span()
            return original_text[start:end], start, end
    return None


def _detect_conflicts(
    original_text: str,
    param_map: dict[str, ParameterSpec],
) -> list[Finding]:
    """Detect conflicting statements deterministically from validation_rules.json."""
    rules = load_kb_file("validation_rules.json")
    conflicts: list[Finding] = []

    for pair in rules.get("conflict_pairs", []):
        span_a = _find_keyword_span(pair.get("keywords_a", []), original_text)
        span_b = _find_keyword_span(pair.get("keywords_b", []), original_text)
        if not span_a or not span_b:
            continue

        quote_1, start_1, end_1 = span_a
        quote_2, start_2, end_2 = span_b
        if start_1 == start_2 and end_1 == end_2:
            continue

        param_id = pair.get("parameter_a", "features")
        spec = param_map.get(param_id)
        label = spec.label if spec else param_id.replace("_", " ").title()
        applicability = spec.applicability if spec else "Applicable"

        conflicts.append(
            Finding(
                parameter_id=param_id,
                label=label,
                status="Conflict",
                quote=quote_1,
                quote_start=start_1,
                quote_end=end_1,
                quote_2=quote_2,
                quote_2_start=start_2,
                quote_2_end=end_2,
                reason=pair.get("reason", "Conflicting requirements detected in the request."),
                priority="Blocker",
                applicability=applicability,
                vague_term=None,
            )
        )

    return conflicts


def validate_findings(
    original_text: str,
    raw_findings: list[Finding],
    parameter_specs: list[ParameterSpec],
    warnings: list[str] | None = None,
) -> tuple[list[Finding], list[str]]:
    """Run deterministic validation on Stage 4 findings and return `(findings, warnings)`."""
    out_warnings = list(warnings or [])
    param_map = {spec.id: spec for spec in parameter_specs}

    # 1. Verify quotes, reject unsupported Confirmed/Unclear, check vague terms & payment separation
    verified_by_param: dict[str, list[Finding]] = {}

    for finding in raw_findings:
        # Stage 4 LLM must never produce Conflict
        if finding.status == "Conflict":
            out_warnings.append(
                f"Ignored LLM-generated Conflict status for '{finding.parameter_id}'; conflicts are determined only by rules."
            )
            continue

        spec = param_map.get(finding.parameter_id)
        label = spec.label if spec else finding.label
        applicability = spec.applicability if spec else finding.applicability
        priority = spec.default_priority if spec else finding.priority

        if finding.status in ("Confirmed", "Unclear"):
            located = find_quote_offsets(finding.quote, original_text)
            if located is None:
                out_warnings.append(
                    f"Rejected unsupported {finding.status} finding for '{finding.parameter_id}' (quote not found in original text)."
                )
                continue

            matched_quote, q_start, q_end = located
            status = finding.status
            reason = finding.reason
            vague_term = finding.vague_term

            # Check freelancer billing vs customer payment gateway separation
            if finding.parameter_id == "payment_gateway" and _is_freelancer_payment_term(matched_quote):
                status = "Unclear"
                reason = (
                    f"{reason} (Quote appears to refer to freelancer-client billing rather than website customer payment processing.)"
                ).strip()

            # Check vague terms against knowledge base
            vague_hit = _detect_vague_term(matched_quote)
            if vague_hit is not None:
                term, definition = vague_hit
                vague_term = term
                if status == "Confirmed":
                    status = "Unclear"
                    reason = f"{reason} Flagged vague term '{term}': {definition}".strip()

            updated = finding.model_copy(
                update={
                    "label": label,
                    "status": status,
                    "quote": matched_quote,
                    "quote_start": q_start,
                    "quote_end": q_end,
                    "reason": reason,
                    "priority": priority,
                    "applicability": applicability,
                    "vague_term": vague_term,
                }
            )
            verified_by_param.setdefault(finding.parameter_id, []).append(updated)

        elif finding.status == "Missing":
            # Missing findings must never contain fabricated quotes
            updated = finding.model_copy(
                update={
                    "label": label,
                    "quote": None,
                    "quote_start": None,
                    "quote_end": None,
                    "quote_2": None,
                    "quote_2_start": None,
                    "quote_2_end": None,
                    "priority": priority,
                    "applicability": applicability,
                    "vague_term": None,
                }
            )
            verified_by_param.setdefault(finding.parameter_id, []).append(updated)

    # 2. Merge duplicate findings for the same parameter
    merged_findings: list[Finding] = []
    for param_id, group in verified_by_param.items():
        if len(group) == 1:
            merged_findings.append(group[0])
            continue

        # Conservative merge: Unclear > Confirmed > Missing
        unclear_items = [f for f in group if f.status == "Unclear"]
        confirmed_items = [f for f in group if f.status == "Confirmed"]
        missing_items = [f for f in group if f.status == "Missing"]

        if unclear_items:
            primary = unclear_items[0]
            others = [f for f in (unclear_items[1:] + confirmed_items) if f.quote != primary.quote]
        elif confirmed_items:
            primary = confirmed_items[0]
            others = [f for f in confirmed_items[1:] if f.quote != primary.quote]
        else:
            primary = missing_items[0]
            others = []

        combined_reasons = " ".join(dict.fromkeys(f.reason for f in group if f.reason))
        second = others[0] if others else None
        merged = primary.model_copy(
            update={
                "reason": combined_reasons,
                "quote_2": second.quote if second else primary.quote_2,
                "quote_2_start": second.quote_start if second else primary.quote_2_start,
                "quote_2_end": second.quote_end if second else primary.quote_2_end,
                "vague_term": primary.vague_term or next((f.vague_term for f in group if f.vague_term), None),
            }
        )
        merged_findings.append(merged)

    # 3. Ensure every Applicable parameter without a finding is marked Missing
    present_params = {f.parameter_id for f in merged_findings}
    for spec in parameter_specs:
        if spec.applicability == "Applicable" and spec.id not in present_params:
            merged_findings.append(
                Finding(
                    parameter_id=spec.id,
                    label=spec.label,
                    status="Missing",
                    quote=None,
                    quote_start=None,
                    quote_end=None,
                    reason=f"{spec.label} was not specified in the project request.",
                    priority=spec.default_priority,
                    applicability=spec.applicability,
                    vague_term=None,
                )
            )

    # 4. Detect conflicts deterministically and append Conflict findings
    conflicts = _detect_conflicts(original_text, param_map)
    merged_findings.extend(conflicts)

    return merged_findings, out_warnings
