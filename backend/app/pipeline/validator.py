"""Stage 5 — Deterministic Validator (Ordinary Python).

Enforces all epistemic safety guarantees:
- Verifies quotes against exact source texts (original_request and client_answer)
  and computes zero-based, end-exclusive character offsets.
- Rejects unsupported Confirmed and Unclear findings.
- Converts vague quoted requirements into Unclear using vague_terms.json.
- Separates website customer payment gateways from freelancer billing terms.
- Merges duplicate findings for the same parameter while preserving all evidence.
- Detects conflicting statements across original_text and client_answers using
  validation_rules.json and generates Conflict findings ONLY inside this module.
- Ensures Missing findings never fabricate quotes or evidence.
- Revalidates previous_findings (including ambiguity-safe legacy quote migration),
  preserves stable finding IDs, and tracks ResolutionMetadata history.
"""

from __future__ import annotations

import re

from app.knowledge_base import load_kb_file
from app.pipeline.parameter_selector import ParameterSpec
from app.schemas.analysis import (
    ClientAnswer,
    Evidence,
    Finding,
    ResolutionEvent,
    ResolutionMetadata,
    ResolutionSource,
)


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


def _entry_matches_quote(entry: dict[str, object], lower_quote: str) -> str | None:
    """Return canonical KB term when `entry` matches `lower_quote` without context exceptions."""
    term = str(entry.get("term", "")).strip()
    if not term:
        return None
    if not re.search(rf"\b{re.escape(term.lower())}\b", lower_quote):
        return None
    raw_exceptions = entry.get("context_exceptions", [])
    exceptions = (
        [str(exc).lower() for exc in raw_exceptions]
        if isinstance(raw_exceptions, list)
        else []
    )
    if any(exc in lower_quote for exc in exceptions):
        return None
    return term


def _detect_vague_term(quote: str) -> tuple[str, str] | None:
    """Check `quote` against vague_terms.json respecting context exceptions."""
    kb = load_kb_file("vague_terms.json")
    lower_quote = quote.lower()

    for entry in kb.get("vague_terms", []):
        matched_term = _entry_matches_quote(entry, lower_quote)
        if matched_term is not None:
            return matched_term, str(
                entry.get("definition", "Vague requirement requires clarification.")
            )

    return None


def validate_vague_term(
    raw_vague_term: str | None,
    quotes: list[str],
) -> str | None:
    """Return canonical KB vague term only when present in KB and active evidence quotes."""
    if not raw_vague_term or not raw_vague_term.strip() or not quotes:
        return None

    target_lower = raw_vague_term.strip().lower()
    kb = load_kb_file("vague_terms.json")
    for entry in kb.get("vague_terms", []):
        term = str(entry.get("term", "")).strip()
        if not term or term.lower() != target_lower:
            continue
        for quote in quotes:
            if quote and _entry_matches_quote(entry, quote.lower()) is not None:
                return term
        return None

    return None


_UNDECIDED_PAYMENT_PATTERNS = (
    re.compile(r"\b(?:have\s+not|haven't|not|never)\s+(?:decided|chosen|selected|picked)\b", re.IGNORECASE),
    re.compile(r"\bundecided\b", re.IGNORECASE),
    re.compile(r"\b(?:not\s+sure|unsure|uncertain|don't\s+know|do\s+not\s+know)\b.*\b(?:payment|provider|gateway)\b", re.IGNORECASE),
    re.compile(r"\b(?:payment\s+provider|payment\s+gateway|provider|gateway)\b.*\b(?:tbd|to\s+be\s+decided|to\s+be\s+determined|tba)\b", re.IGNORECASE),
)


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


def _is_undecided_payment_provider(quote: str) -> bool:
    """Return True when quote expresses payment acceptance with an undecided provider."""
    cleaned = quote.strip()
    if not cleaned:
        return False
    return any(pattern.search(cleaned) for pattern in _UNDECIDED_PAYMENT_PATTERNS)


def _find_keyword_span(
    keywords: list[str],
    source_text: str,
    exclude_span: tuple[int, int] | None = None,
) -> tuple[str, int, int] | None:
    """Find the first matching keyword/phrase span in `source_text`, skipping overlaps."""
    lower_text = source_text.lower()
    for kw in keywords:
        kw_clean = kw.strip().lower()
        if not kw_clean:
            continue
        for match in re.finditer(rf"\b{re.escape(kw_clean)}\b", lower_text):
            start, end = match.span()
            if exclude_span is not None:
                ex_start, ex_end = exclude_span
                if not (end <= ex_start or start >= ex_end):
                    continue
            return source_text[start:end], start, end
    return None


def _find_keyword_evidence(
    keywords: list[str],
    sources: list[tuple[str, str, str]],
    exclude: Evidence | None = None,
) -> Evidence | None:
    """Find the first matching keyword span across ordered `(source, source_id, text)` entries."""
    for src_type, src_id, src_text in sources:
        ex_span = (
            (exclude.quote_start, exclude.quote_end)
            if exclude is not None and exclude.source == src_type and exclude.source_id == src_id
            else None
        )
        span = _find_keyword_span(keywords, src_text, exclude_span=ex_span)
        if span is not None:
            matched, start, end = span
            return Evidence(
                source=src_type,  # type: ignore[arg-type]
                source_id=src_id,
                quote=matched,
                quote_start=start,
                quote_end=end,
            )
    return None


def _legacy_quote_fields(evidence: list[Evidence]) -> dict[str, object]:
    """Dual-write evidence[0..1] into legacy flat quote fields for backward compatibility."""
    first = evidence[0] if len(evidence) >= 1 else None
    second = evidence[1] if len(evidence) >= 2 else None
    return {
        "quote": first.quote if first else None,
        "quote_start": first.quote_start if first else None,
        "quote_end": first.quote_end if first else None,
        "quote_2": second.quote if second else None,
        "quote_2_start": second.quote_start if second else None,
        "quote_2_end": second.quote_end if second else None,
    }


def _dedupe_evidence(items: list[Evidence]) -> list[Evidence]:
    """Deduplicate verified Evidence objects while preserving insertion order."""
    seen: set[tuple[str, str, int, int]] = set()
    unique: list[Evidence] = []
    for ev in items:
        key = (ev.source, ev.source_id, ev.quote_start, ev.quote_end)
        if key not in seen:
            seen.add(key)
            unique.append(ev)
    return unique


def _verify_evidence_item(
    ev: Evidence,
    original_text: str,
    answer_by_id: dict[str, ClientAnswer],
) -> Evidence | None:
    """Revalidate an Evidence object against its referenced source text."""
    if ev.source == "original_request":
        if ev.source_id != "original_request":
            return None
        source_text = original_text
        expected_id = "original_request"
    else:
        ans = answer_by_id.get(ev.source_id)
        if ans is None:
            return None
        source_text = ans.text
        expected_id = ans.answer_id

    if (
        0 <= ev.quote_start < ev.quote_end <= len(source_text)
        and source_text[ev.quote_start : ev.quote_end].lower() == ev.quote.lower()
    ):
        matched = source_text[ev.quote_start : ev.quote_end]
        return Evidence(
            source=ev.source,
            source_id=expected_id,
            quote=matched,
            quote_start=ev.quote_start,
            quote_end=ev.quote_end,
        )

    located = find_quote_offsets(ev.quote, source_text)
    if located is None:
        return None
    matched, start, end = located
    return Evidence(
        source=ev.source,
        source_id=expected_id,
        quote=matched,
        quote_start=start,
        quote_end=end,
    )


def _locate_raw_quote_evidence(
    quote: str | None,
    quote_start: int | None,
    quote_end: int | None,
    parameter_id: str,
    original_text: str,
    answers_by_param: dict[str, list[ClientAnswer]],
    all_answers: list[ClientAnswer],
) -> Evidence | None:
    """Verify a raw quote string against original_text or client_answers."""
    if not quote:
        return None

    cleaned = quote.strip().strip("\"'")
    if not cleaned:
        return None

    # Candidate client answers: prefer answers matching parameter_id, then any remaining
    param_answers = answers_by_param.get(parameter_id, [])
    other_answers = [a for a in all_answers if a.parameter_id != parameter_id]
    ordered_sources: list[tuple[str, str, str]] = [
        ("original_request", "original_request", original_text),
        *[("client_answer", a.answer_id, a.text) for a in param_answers],
        *[("client_answer", a.answer_id, a.text) for a in other_answers],
    ]

    # If offsets are supplied and uniquely verify a slice, prefer that source
    if quote_start is not None and quote_end is not None and 0 <= quote_start < quote_end:
        offset_matches: list[Evidence] = []
        for src_type, src_id, src_text in ordered_sources:
            if quote_end <= len(src_text) and src_text[quote_start:quote_end].lower() == cleaned.lower():
                offset_matches.append(
                    Evidence(
                        source=src_type,  # type: ignore[arg-type]
                        source_id=src_id,
                        quote=src_text[quote_start:quote_end],
                        quote_start=quote_start,
                        quote_end=quote_end,
                    )
                )
        if len(offset_matches) == 1:
            return offset_matches[0]

    for src_type, src_id, src_text in ordered_sources:
        located = find_quote_offsets(cleaned, src_text)
        if located is not None:
            matched, start, end = located
            return Evidence(
                source=src_type,  # type: ignore[arg-type]
                source_id=src_id,
                quote=matched,
                quote_start=start,
                quote_end=end,
            )

    return None


def _migrate_legacy_quotes(
    prev: Finding,
    original_text: str,
    all_answers: list[ClientAnswer],
    out_warnings: list[str],
) -> list[Evidence]:
    """Migrate flat quote/quote_2 on a legacy previous_finding with ambiguity protection."""
    all_sources: list[tuple[str, str, str]] = [
        ("original_request", "original_request", original_text),
        *[("client_answer", a.answer_id, a.text) for a in all_answers],
    ]
    candidates = [
        (prev.quote, prev.quote_start, prev.quote_end),
        (prev.quote_2, prev.quote_2_start, prev.quote_2_end),
    ]
    verified: list[Evidence] = []

    for l_quote, l_start, l_end in candidates:
        if not l_quote or not l_quote.strip().strip("\"'"):
            continue
        cleaned = l_quote.strip().strip("\"'")

        matches: list[Evidence] = []
        for src_type, src_id, src_text in all_sources:
            located = find_quote_offsets(cleaned, src_text)
            if located is not None:
                matched, start, end = located
                matches.append(
                    Evidence(
                        source=src_type,  # type: ignore[arg-type]
                        source_id=src_id,
                        quote=matched,
                        quote_start=start,
                        quote_end=end,
                    )
                )

        if len(matches) == 1:
            verified.append(matches[0])
            continue

        if len(matches) == 0:
            out_warnings.append(
                f"Rejected unverifiable legacy quote '{cleaned}' for '{prev.parameter_id}'."
            )
            continue

        # Multiple sources matched: check whether legacy offsets uniquely disambiguate
        if l_start is not None and l_end is not None and 0 <= l_start < l_end:
            offset_matches = [
                Evidence(
                    source=src_type,  # type: ignore[arg-type]
                    source_id=src_id,
                    quote=src_text[l_start:l_end],
                    quote_start=l_start,
                    quote_end=l_end,
                )
                for src_type, src_id, src_text in all_sources
                if l_end <= len(src_text) and src_text[l_start:l_end].lower() == cleaned.lower()
            ]
            if len(offset_matches) == 1:
                verified.append(offset_matches[0])
                continue

        out_warnings.append(
            f"Rejected ambiguous legacy quote '{cleaned}' for '{prev.parameter_id}' (matched multiple sources)."
        )

    return _dedupe_evidence(verified)


def _revalidate_previous_finding(
    prev: Finding,
    original_text: str,
    answer_by_id: dict[str, ClientAnswer],
    all_answers: list[ClientAnswer],
    out_warnings: list[str],
) -> list[Evidence]:
    """Revalidate all evidence (or legacy quotes) carried by a previous_finding."""
    if prev.evidence:
        verified: list[Evidence] = []
        for ev in prev.evidence:
            checked = _verify_evidence_item(ev, original_text, answer_by_id)
            if checked is None:
                out_warnings.append(
                    f"Dropped unverifiable previous {ev.source} evidence '{ev.quote}' for '{prev.parameter_id}' (source_id='{ev.source_id}')."
                )
            else:
                verified.append(checked)
        return _dedupe_evidence(verified)

    if prev.quote or prev.quote_2:
        return _migrate_legacy_quotes(prev, original_text, all_answers, out_warnings)

    return []


def _apply_evidence_rules(
    parameter_id: str,
    initial_status: str,
    initial_reason: str,
    initial_vague_term: str | None,
    evidence: list[Evidence],
) -> tuple[str, str, str | None]:
    """Apply payment separation, undecided-provider, and vague-term checks."""
    status = initial_status
    reason = initial_reason
    # When a Confirmed finding already carries clarifying client_answer evidence alongside
    # superseded original_request quotes, evaluate rules against the active client answers.
    active_evidence = evidence
    if initial_status == "Confirmed":
        client_evidence = [ev for ev in evidence if ev.source == "client_answer"]
        if client_evidence:
            active_evidence = client_evidence

    vague_term = validate_vague_term(
        initial_vague_term,
        [ev.quote for ev in active_evidence],
    )

    for ev in active_evidence:
        if parameter_id == "payment_gateway" and _is_freelancer_payment_term(ev.quote):
            status = "Unclear"
            note = "(Quote appears to refer to freelancer-client billing rather than website customer payment processing.)"
            if note not in reason:
                reason = f"{reason} {note}".strip()

        if parameter_id == "payment_gateway" and _is_undecided_payment_provider(ev.quote):
            if status == "Confirmed":
                status = "Unclear"
            note = "(Payment acceptance is requested, but the payment provider has not been decided.)"
            if note not in reason:
                reason = f"{reason} {note}".strip()

        vague_hit = _detect_vague_term(ev.quote)
        if vague_hit is not None:
            term, definition = vague_hit
            vague_term = vague_term or term
            if status == "Confirmed":
                status = "Unclear"
                flag = f"Flagged vague term '{term}': {definition}"
                if flag not in reason:
                    reason = f"{reason} {flag}".strip()

    return status, reason, vague_term


def _deterministic_conflict_id(pair: dict[str, object]) -> tuple[str, str]:
    """Compute a stable, order-independent `(finding_id, rule_key)` for a conflict rule."""
    rule_id = str(pair.get("id", "")).strip()
    if rule_id:
        return f"conflict:{rule_id}", rule_id
    p_a = str(pair.get("parameter_a", "features"))
    p_b = str(pair.get("parameter_b", "features"))
    sorted_pair = sorted([p_a, p_b])
    key = f"{sorted_pair[0]}:{sorted_pair[1]}"
    return f"conflict:{key}", key


def _match_previous_ordinary(
    parameter_id: str,
    candidate_id: str,
    prev_ordinary: list[Finding],
) -> Finding | None:
    """Match a previous ordinary finding: exact finding_id (preferring resolution history), then parameter."""
    if candidate_id:
        exact = [
            prev
            for prev in prev_ordinary
            if prev.finding_id and prev.finding_id == candidate_id
        ]
        if exact:
            with_res = [prev for prev in exact if prev.resolution is not None]
            return with_res[-1] if with_res else exact[0]
    with_history = [
        prev
        for prev in prev_ordinary
        if prev.parameter_id == parameter_id and prev.resolution is not None
    ]
    if with_history:
        return with_history[-1]
    for prev in prev_ordinary:
        if prev.parameter_id == parameter_id:
            return prev
    return None


def _match_previous_conflict(
    conflict_id: str,
    param_a: str,
    param_b: str,
    prev_conflicts: list[Finding],
) -> Finding | None:
    """Match a previous conflict finding: exact finding_id first, then sorted parameter pair."""
    for prev in prev_conflicts:
        if prev.finding_id and prev.finding_id == conflict_id:
            return prev
    target_pair = sorted([param_a, param_b])
    pair_id = f"conflict:{target_pair[0]}:{target_pair[1]}"
    for prev in prev_conflicts:
        if prev.finding_id and prev.finding_id == pair_id:
            return prev
    return None


def _build_resolution(
    prev: Finding | None,
    new_status: str,
    evidence: list[Evidence],
    reason: str,
    conflict_rule_key: str | None = None,
) -> ResolutionMetadata | None:
    """Compute updated ResolutionMetadata and append ResolutionEvent on status changes."""
    if prev is None:
        return None

    history = list(prev.resolution.history) if prev.resolution else []
    prev_status = prev.status

    if prev_status == new_status:
        if new_status == "Confirmed":
            return prev.resolution
        return ResolutionMetadata(state="unresolved", history=history)

    # Determine transition source attribution
    ev_source: ResolutionSource
    ev_source_id: str
    ev_idx: int | None
    if new_status == "Conflict":
        ev_source = "conflict_rule"
        ev_source_id = conflict_rule_key or "conflict_rule"
        ev_idx = None
        explanation = reason
    elif evidence:
        ev0 = evidence[0]
        ev_source = ev0.source
        ev_source_id = ev0.source_id
        ev_idx = 0
        if new_status == "Confirmed":
            explanation = f"Resolved via verified {ev0.source} evidence '{ev0.source_id}'."
        else:
            explanation = f"Transitioned from {prev_status} to {new_status} via {ev0.source} '{ev0.source_id}': {reason}"
    else:
        ev_source = "validator"
        ev_source_id = "validator"
        ev_idx = None
        explanation = f"Transitioned from {prev_status} to {new_status}: {reason}"

    if prev_status in ("Missing", "Unclear", "Conflict") and new_status == "Confirmed" and evidence:
        new_state = "resolved"
    elif prev_status == "Confirmed" and new_status in ("Missing", "Unclear", "Conflict"):
        new_state = "reopened"
    else:
        new_state = "unresolved"

    history.append(
        ResolutionEvent(
            previous_status=prev_status,  # type: ignore[arg-type]
            new_status=new_status,  # type: ignore[arg-type]
            source=ev_source,
            source_id=ev_source_id,
            evidence_index=ev_idx,
            explanation=explanation,
        )
    )
    return ResolutionMetadata(state=new_state, history=history)  # type: ignore[arg-type]


_CLAUSE_BOUNDARY_RE = re.compile(r"[.!?;,]")
_PRE_NEGATION_RE = re.compile(
    r"\b(?:no|not|without|never|exclude|excluded|excluding|omit|omitted|skip|drop|avoid|reject|don't|do\s+not|doesn't|does\s+not|didn't|did\s+not|won't|will\s+not|shouldn't|should\s+not|can't|cannot)\b",
    re.IGNORECASE,
)
_POST_NEGATION_RE = re.compile(
    r"^\s*(?:is|are|was|were)?\s*(?:not\s+(?:needed|required|wanted|included|supported)|excluded|omitted|optional)\b",
    re.IGNORECASE,
)


def _find_affirmative_keyword_span(
    keywords: list[str],
    source_text: str,
    exclude_span: tuple[int, int] | None = None,
) -> tuple[str, int, int] | None:
    """Find the first non-negated keyword span in `source_text`, skipping overlaps."""
    lower_text = source_text.lower()
    for kw in keywords:
        kw_clean = kw.strip().lower()
        if not kw_clean:
            continue
        inherently_negative = kw_clean.startswith(("no ", "without "))
        for match in re.finditer(rf"\b{re.escape(kw_clean)}\b", lower_text):
            start, end = match.span()
            if exclude_span is not None:
                ex_start, ex_end = exclude_span
                if not (end <= ex_start or start >= ex_end):
                    continue
            if not inherently_negative:
                prefix_parts = _CLAUSE_BOUNDARY_RE.split(lower_text[:start])
                clause_prefix = prefix_parts[-1] if prefix_parts else ""
                suffix_parts = _CLAUSE_BOUNDARY_RE.split(lower_text[end:], maxsplit=1)
                clause_suffix = suffix_parts[0] if suffix_parts else ""
                if _PRE_NEGATION_RE.search(clause_prefix) or _POST_NEGATION_RE.search(clause_suffix):
                    continue
            return source_text[start:end], start, end
    return None


def _answer_selects_conflict_side(
    ans_text: str,
    keywords_a: list[str],
    keywords_b: list[str],
) -> str:
    """Classify whether `ans_text` selects side 'a', 'b', 'both', or 'neither'."""
    span_a = _find_affirmative_keyword_span(keywords_a, ans_text)
    span_b = _find_affirmative_keyword_span(
        keywords_b,
        ans_text,
        exclude_span=(span_a[1], span_a[2]) if span_a is not None else None,
    )
    if span_a is not None and span_b is not None:
        return "both"
    if span_a is not None:
        return "a"
    if span_b is not None:
        return "b"
    return "neither"


def _unclear_client_answer_selects_side(
    keywords_a: list[str],
    keywords_b: list[str],
    finding: Finding,
    answer_by_id: dict[str, ClientAnswer],
) -> bool:
    """Return True if an Unclear finding's client_answer clearly picks one conflict side."""
    sides: set[str] = set()
    for ev in finding.evidence:
        if ev.source == "client_answer" and ev.source_id in answer_by_id:
            side = _answer_selects_conflict_side(
                answer_by_id[ev.source_id].text,
                keywords_a,
                keywords_b,
            )
            if side == "both":
                return False
            if side in ("a", "b"):
                sides.add(side)
    return len(sides) == 1


def _has_contradictory_client_answers(
    keywords_a: list[str],
    keywords_b: list[str],
    client_answers: list[ClientAnswer],
    param_a: str,
    param_b: str,
) -> bool:
    """Return True if client answers for the rule contain both sides of a contradiction."""
    relevant_answers = [
        ans for ans in client_answers if ans.parameter_id in {param_a, param_b}
    ]
    for ans in relevant_answers:
        if _answer_selects_conflict_side(ans.text, keywords_a, keywords_b) == "both":
            return True

    sources_a: list[tuple[str, str, str]] = [
        ("client_answer", ans.answer_id, ans.text)
        for ans in client_answers
        if ans.parameter_id == param_a
    ]
    sources_b: list[tuple[str, str, str]] = [
        ("client_answer", ans.answer_id, ans.text)
        for ans in client_answers
        if ans.parameter_id == param_b
    ]
    if not sources_a or not sources_b:
        return False
    for _, src_id_a, text_a in sources_a:
        span_a = _find_affirmative_keyword_span(keywords_a, text_a)
        if span_a is None:
            continue
        for _, src_id_b, text_b in sources_b:
            ex_span = (span_a[1], span_a[2]) if src_id_a == src_id_b else None
            span_b = _find_affirmative_keyword_span(keywords_b, text_b, exclude_span=ex_span)
            if span_b is not None:
                return True
    return False


def _client_answer_matches_keywords(
    keywords: list[str],
    finding: Finding,
    answer_by_id: dict[str, ClientAnswer],
) -> bool:
    """Return True if any client_answer evidence on `finding` triggers `keywords`."""
    ans_sources: list[tuple[str, str, str]] = []
    for ev in finding.evidence:
        if ev.source == "client_answer" and ev.source_id in answer_by_id:
            ans = answer_by_id[ev.source_id]
            ans_sources.append(("client_answer", ans.answer_id, ans.text))
    if not ans_sources:
        return False
    return _find_keyword_evidence(keywords, ans_sources) is not None


def _detect_conflicts(
    original_text: str,
    client_answers: list[ClientAnswer],
    param_map: dict[str, ParameterSpec],
    prev_conflicts: list[Finding],
    merged_findings: list[Finding] | None = None,
    prev_ordinary: list[Finding] | None = None,
) -> list[Finding]:
    """Detect conflicts & non-conflict rule concerns deterministically from validation_rules.json."""
    rules = load_kb_file("validation_rules.json")
    conflicts: list[Finding] = []
    orig_source: tuple[str, str, str] = ("original_request", "original_request", original_text)
    answer_by_id = {ans.answer_id: ans for ans in client_answers}
    findings_list = merged_findings if merged_findings is not None else []
    prev_ord_list = prev_ordinary if prev_ordinary is not None else []

    for pair in rules.get("conflict_pairs", []):
        param_id = str(pair.get("parameter_a", "features"))
        param_b = str(pair.get("parameter_b", "features"))
        keywords_a = pair.get("keywords_a", [])
        keywords_b = pair.get("keywords_b", [])

        sources_a: list[tuple[str, str, str]] = [
            orig_source,
            *[
                ("client_answer", ans.answer_id, ans.text)
                for ans in client_answers
                if ans.parameter_id == param_id
            ],
        ]
        sources_b: list[tuple[str, str, str]] = [
            orig_source,
            *[
                ("client_answer", ans.answer_id, ans.text)
                for ans in client_answers
                if ans.parameter_id == param_b
            ],
        ]

        ev_a = _find_keyword_evidence(keywords_a, sources_a)
        if ev_a is None:
            continue
        ev_b = _find_keyword_evidence(keywords_b, sources_b, exclude=ev_a)
        if ev_b is None:
            continue

        if (
            ev_a.source == ev_b.source
            and ev_a.source_id == ev_b.source_id
            and ev_a.quote_start == ev_b.quote_start
            and ev_a.quote_end == ev_b.quote_end
        ):
            continue

        spec = param_map.get(param_id)
        label = spec.label if spec else param_id.replace("_", " ").title()
        applicability = spec.applicability if spec else "Applicable"
        reason = str(pair.get("reason", "Conflicting requirements detected in the request."))
        generates_conflict = bool(pair.get("generates_conflict", True))

        if not generates_conflict:
            # Non-conflict rule (e.g., feasibility_concern): never generate Conflict;
            # downgrade/flag parameter_a as Unclear unless resolved by a clear client_answer.
            target_idx = next(
                (i for i, f in enumerate(findings_list) if f.parameter_id == param_id),
                None,
            )
            if target_idx is not None:
                existing = findings_list[target_idx]
                has_clear_client_answer = (
                    existing.status == "Confirmed"
                    and any(ev.source == "client_answer" for ev in existing.evidence)
                    and not _client_answer_matches_keywords(keywords_a, existing, answer_by_id)
                )
                if not has_clear_client_answer:
                    base_ev = [] if existing.status == "Missing" else list(existing.evidence)
                    combined_ev = _dedupe_evidence([*base_ev, ev_a, ev_b])
                    updated_reason = (
                        reason
                        if existing.status == "Missing" or reason in existing.reason
                        else f"{existing.reason} {reason}".strip()
                    )
                    prev_match = _match_previous_ordinary(
                        param_id, existing.finding_id or f"finding:{param_id}", prev_ord_list
                    )
                    resolution = _build_resolution(
                        prev=prev_match,
                        new_status="Unclear",
                        evidence=combined_ev,
                        reason=updated_reason,
                    )
                    findings_list[target_idx] = existing.model_copy(
                        update={
                            "status": "Unclear",
                            "evidence": combined_ev,
                            "resolution": resolution,
                            "reason": updated_reason,
                            **_legacy_quote_fields(combined_ev),
                        }
                    )
            continue

        conflict_id, rule_key = _deterministic_conflict_id(pair)
        prev = _match_previous_conflict(conflict_id, param_id, param_b, prev_conflicts)
        final_id = prev.finding_id if (prev and prev.finding_id) else conflict_id

        # Check whether a verified client_answer resolves this contradiction
        contradicted_in_answers = _has_contradictory_client_answers(
            keywords_a, keywords_b, client_answers, param_id, param_b
        )
        resolving_idx = None
        if not contradicted_in_answers:
            resolving_idx = next(
                (
                    i
                    for i, f in enumerate(findings_list)
                    if f.parameter_id in {param_id, param_b}
                    and f.status == "Confirmed"
                    and any(ev.source == "client_answer" for ev in f.evidence)
                ),
                None,
            )
            if resolving_idx is None:
                resolving_idx = next(
                    (
                        i
                        for i, f in enumerate(findings_list)
                        if f.parameter_id in {param_id, param_b}
                        and f.status == "Unclear"
                        and _unclear_client_answer_selects_side(
                            keywords_a, keywords_b, f, answer_by_id
                        )
                    ),
                    None,
                )

        if resolving_idx is not None:
            resolving = findings_list[resolving_idx]
            confirmed_ev = [
                ev for ev in resolving.evidence if ev.source == "client_answer"
            ] or list(resolving.evidence)
            combined_ev = _dedupe_evidence([*confirmed_ev, *resolving.evidence, ev_a, ev_b])

            if prev is not None:
                has_ordinary_prev = _match_previous_ordinary(
                    resolving.parameter_id, resolving.finding_id, prev_ord_list
                ) is not None
                resolved_id = (
                    resolving.finding_id
                    if (has_ordinary_prev and resolving.finding_id)
                    else (prev.finding_id or resolving.finding_id)
                )
                conflict_resolution = _build_resolution(
                    prev=prev,
                    new_status=resolving.status,
                    evidence=combined_ev,
                    reason=resolving.reason,
                )
                merged_history = list(prev.resolution.history) if prev.resolution else []
                if conflict_resolution is not None and conflict_resolution.history:
                    latest_event = conflict_resolution.history[-1]
                    existing_history = (
                        list(resolving.resolution.history)
                        if (has_ordinary_prev and resolving.resolution)
                        else merged_history
                    )
                    if existing_history and existing_history[-1] != latest_event:
                        combined_history = [*existing_history, latest_event]
                    elif not existing_history:
                        combined_history = [latest_event]
                    else:
                        combined_history = existing_history
                    final_resolution: ResolutionMetadata | None = ResolutionMetadata(
                        state=conflict_resolution.state,
                        history=combined_history,
                    )
                else:
                    final_resolution = resolving.resolution
            else:
                resolved_id = resolving.finding_id
                final_resolution = resolving.resolution

            findings_list[resolving_idx] = resolving.model_copy(
                update={
                    "finding_id": resolved_id,
                    "evidence": combined_ev,
                    "resolution": final_resolution,
                    **_legacy_quote_fields(confirmed_ev),
                }
            )
            continue

        evidence = [ev_a, ev_b]
        resolution = _build_resolution(
            prev=prev,
            new_status="Conflict",
            evidence=evidence,
            reason=reason,
            conflict_rule_key=rule_key,
        )

        conflicts.append(
            Finding(
                finding_id=final_id,
                parameter_id=param_id,
                label=label,
                status="Conflict",
                evidence=evidence,
                resolution=resolution,
                reason=reason,
                priority="Blocker",
                applicability=applicability,
                vague_term=None,
                **_legacy_quote_fields(evidence),  # type: ignore[arg-type]
            )
        )

    return conflicts


def _sanitize_client_reason(reason: str, param_map: dict[str, ParameterSpec]) -> str:
    """Remove internal parameter IDs and developer meta-phrasing from client-facing reasons."""
    cleaned = reason.strip()
    if not cleaned:
        return cleaned

    # Remove boilerplate LLM meta-commentary such as ", which aligns with the 'payment_gateway' parameter."
    cleaned = re.sub(
        r",?\s*which\s+(?:aligns|corresponds|maps)\s+with\s+(?:the\s+)?['\"`]?[a-z][a-z0-9_]*['\"`]?\s+parameter\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\bthe\s+statement\s+(?:clearly\s+|explicitly\s+)?(?:indicates|shows|mentions|states)\s+(?:that\s+)?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )

    # Replace any remaining internal snake_case parameter IDs with their human-readable label
    for pid, spec in param_map.items():
        if "_" not in pid:
            continue
        pattern = re.compile(rf"['\"`]?{re.escape(pid)}['\"`]?")
        if pattern.search(cleaned):
            cleaned = pattern.sub(spec.label, cleaned)

    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def validate_findings(
    original_text: str,
    raw_findings: list[Finding],
    parameter_specs: list[ParameterSpec],
    warnings: list[str] | None = None,
    *,
    client_answers: list[ClientAnswer] | None = None,
    previous_findings: list[Finding] | None = None,
) -> tuple[list[Finding], list[str]]:
    """Run deterministic validation on Stage 4 findings and return `(findings, warnings)`."""
    out_warnings = list(warnings or [])
    param_map = {spec.id: spec for spec in parameter_specs}

    all_answers = list(client_answers or [])
    answer_by_id: dict[str, ClientAnswer] = {}
    answers_by_param: dict[str, list[ClientAnswer]] = {}
    for ans in all_answers:
        if ans.answer_id not in answer_by_id:
            answer_by_id[ans.answer_id] = ans
            answers_by_param.setdefault(ans.parameter_id, []).append(ans)
        else:
            out_warnings.append(f"Duplicate answer_id '{ans.answer_id}' ignored in validator.")

    prev_list = list(previous_findings or [])
    prev_ordinary = [f for f in prev_list if f.status != "Conflict"]
    prev_conflicts = [f for f in prev_list if f.status == "Conflict"]

    # Revalidate previous ordinary findings first (never blindly trusted)
    revalidated_prev_by_param: dict[str, list[tuple[Finding, list[Evidence]]]] = {}
    for prev in prev_ordinary:
        surviving_ev = _revalidate_previous_finding(
            prev, original_text, answer_by_id, all_answers, out_warnings
        )
        revalidated_prev_by_param.setdefault(prev.parameter_id, []).append(
            (prev, surviving_ev)
        )

    # 1. Verify quotes/evidence on raw_findings, reject unsupported Confirmed/Unclear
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
            verified_ev: list[Evidence] = []

            if finding.evidence:
                for ev in finding.evidence:
                    checked = _verify_evidence_item(ev, original_text, answer_by_id)
                    if checked is None:
                        out_warnings.append(
                            f"Rejected unsupported {finding.status} evidence '{ev.quote}' for '{finding.parameter_id}'."
                        )
                    else:
                        verified_ev.append(checked)
            else:
                ev1 = _locate_raw_quote_evidence(
                    finding.quote,
                    finding.quote_start,
                    finding.quote_end,
                    finding.parameter_id,
                    original_text,
                    answers_by_param,
                    all_answers,
                )
                if ev1 is not None:
                    verified_ev.append(ev1)
                if finding.quote_2:
                    ev2 = _locate_raw_quote_evidence(
                        finding.quote_2,
                        finding.quote_2_start,
                        finding.quote_2_end,
                        finding.parameter_id,
                        original_text,
                        answers_by_param,
                        all_answers,
                    )
                    if ev2 is not None:
                        verified_ev.append(ev2)

            verified_ev = _dedupe_evidence(verified_ev)
            if not verified_ev:
                out_warnings.append(
                    f"Rejected unsupported {finding.status} finding for '{finding.parameter_id}' (quote not found in original text)."
                )
                continue

            status, reason, vague_term = _apply_evidence_rules(
                finding.parameter_id,
                finding.status,
                finding.reason,
                finding.vague_term,
                verified_ev,
            )

            updated = finding.model_copy(
                update={
                    "label": label,
                    "status": status,
                    "evidence": verified_ev,
                    "reason": reason,
                    "priority": priority,
                    "applicability": applicability,
                    "vague_term": vague_term,
                    **_legacy_quote_fields(verified_ev),
                }
            )
            verified_by_param.setdefault(finding.parameter_id, []).append(updated)

        elif finding.status == "Missing":
            # Missing findings must never contain fabricated quotes or evidence
            updated = finding.model_copy(
                update={
                    "label": label,
                    "evidence": [],
                    "priority": priority,
                    "applicability": applicability,
                    "vague_term": None,
                    **_legacy_quote_fields([]),
                }
            )
            verified_by_param.setdefault(finding.parameter_id, []).append(updated)

    # Carry forward revalidated previous findings when EITHER:
    # 1) raw_findings emitted no findings or only un-evidenced Missing drafts for param_id
    #    (established Unclear > Confirmed > Missing rule: verified historical evidence
    #    takes precedence over an un-evidenced Missing draft), OR
    # 2) revalidated previous_findings contain valid verified evidence not emitted in
    #    raw_findings (e.g., a resolved client_answer omitted when raw has only Unclear
    #    original_request).
    for param_id, prev_entries in revalidated_prev_by_param.items():
        spec = param_map.get(param_id)
        if spec is not None and spec.applicability != "Applicable":
            continue

        existing_group = verified_by_param.get(param_id, [])
        existing_ev_keys = {
            (ev.source, ev.source_id, ev.quote_start, ev.quote_end)
            for f in existing_group
            for ev in f.evidence
        }
        only_missing_emitted = bool(existing_group) and all(
            f.status == "Missing" for f in existing_group
        )

        for prev, surviving_ev in prev_entries:
            if prev.status not in ("Confirmed", "Unclear") or not surviving_ev:
                continue

            has_unemitted_evidence = any(
                (ev.source, ev.source_id, ev.quote_start, ev.quote_end)
                not in existing_ev_keys
                for ev in surviving_ev
            )
            if existing_group and not only_missing_emitted and not has_unemitted_evidence:
                continue

            status, reason, vague_term = _apply_evidence_rules(
                param_id,
                prev.status,
                prev.reason,
                prev.vague_term,
                surviving_ev,
            )
            carried = prev.model_copy(
                update={
                    "label": spec.label if spec else prev.label,
                    "status": status,
                    "evidence": surviving_ev,
                    "reason": reason,
                    "priority": spec.default_priority if spec else prev.priority,
                    "applicability": spec.applicability if spec else prev.applicability,
                    "vague_term": vague_term,
                    **_legacy_quote_fields(surviving_ev),
                }
            )
            verified_by_param.setdefault(param_id, []).append(carried)
            for ev in surviving_ev:
                existing_ev_keys.add(
                    (ev.source, ev.source_id, ev.quote_start, ev.quote_end)
                )

    # 2. Merge duplicate findings for the same parameter
    merged_findings: list[Finding] = []
    for param_id, group in verified_by_param.items():
        if len(group) == 1:
            merged = group[0]
        else:
            # Conservative merge: Unclear > Confirmed > Missing, except when a
            # verified non-vague Confirmed client_answer clarifies an original_request Unclear.
            unclear_items = [f for f in group if f.status == "Unclear"]
            confirmed_items = [f for f in group if f.status == "Confirmed"]
            missing_items = [f for f in group if f.status == "Missing"]

            client_confirmed = [
                f
                for f in confirmed_items
                if any(ev.source == "client_answer" for ev in f.evidence)
            ]
            all_unclear_from_original = bool(unclear_items) and all(
                bool(f.evidence) and all(ev.source == "original_request" for ev in f.evidence)
                for f in unclear_items
            )

            if unclear_items and client_confirmed and all_unclear_from_original:
                primary = client_confirmed[0]
                other_confirmed = [f for f in confirmed_items if f not in client_confirmed]
                evidence_pool = [
                    ev
                    for f in (client_confirmed + other_confirmed + unclear_items)
                    for ev in f.evidence
                ]
            elif unclear_items:
                primary = unclear_items[0]
                evidence_pool = [ev for f in (unclear_items + confirmed_items) for ev in f.evidence]
            elif confirmed_items:
                primary = confirmed_items[0]
                evidence_pool = [ev for f in confirmed_items for ev in f.evidence]
            else:
                primary = missing_items[0]
                evidence_pool = []

            combined_evidence = _dedupe_evidence(evidence_pool)
            reason_sources = (
                [f for f in group if f.status in ("Confirmed", "Unclear")]
                if primary.status in ("Confirmed", "Unclear")
                else group
            )
            combined_reasons = " ".join(
                dict.fromkeys(f.reason for f in reason_sources if f.reason)
            )
            vague_term = (
                None
                if primary.status == "Confirmed"
                else (primary.vague_term or next((f.vague_term for f in group if f.vague_term), None))
            )
            merged = primary.model_copy(
                update={
                    "evidence": combined_evidence,
                    "reason": combined_reasons,
                    "vague_term": vague_term,
                    **_legacy_quote_fields(combined_evidence),
                }
            )

        # Preserve any verified historical evidence (e.g. original_request) from
        # revalidated previous_findings when the current pass emitted only client_answer.
        if merged.status in ("Confirmed", "Unclear"):
            historical_ev = [
                ev
                for prev, surviving_ev in revalidated_prev_by_param.get(param_id, [])
                if prev.status in ("Confirmed", "Unclear") and surviving_ev
                for ev in surviving_ev
            ]
            if historical_ev:
                merged_evidence = _dedupe_evidence([*merged.evidence, *historical_ev])
                if len(merged_evidence) != len(merged.evidence):
                    merged = merged.model_copy(
                        update={
                            "evidence": merged_evidence,
                            **_legacy_quote_fields(merged_evidence),
                        }
                    )

        candidate_id = merged.finding_id or f"finding:{param_id}"
        prev_match = _match_previous_ordinary(param_id, candidate_id, prev_ordinary)
        final_id = prev_match.finding_id if (prev_match and prev_match.finding_id) else candidate_id
        resolution = _build_resolution(
            prev=prev_match,
            new_status=merged.status,
            evidence=merged.evidence,
            reason=merged.reason,
        )
        merged_findings.append(
            merged.model_copy(update={"finding_id": final_id, "resolution": resolution})
        )

    # 3. Ensure every Applicable parameter without a finding is marked Missing
    present_params = {f.parameter_id for f in merged_findings}
    for spec in parameter_specs:
        if spec.applicability == "Applicable" and spec.id not in present_params:
            candidate_id = f"finding:{spec.id}"
            prev_match = _match_previous_ordinary(spec.id, candidate_id, prev_ordinary)
            final_id = prev_match.finding_id if (prev_match and prev_match.finding_id) else candidate_id
            reason = f"{spec.label} was not specified in the project request."
            resolution = _build_resolution(
                prev=prev_match,
                new_status="Missing",
                evidence=[],
                reason=reason,
            )
            merged_findings.append(
                Finding(
                    finding_id=final_id,
                    parameter_id=spec.id,
                    label=spec.label,
                    status="Missing",
                    evidence=[],
                    resolution=resolution,
                    reason=reason,
                    priority=spec.default_priority,
                    applicability=spec.applicability,
                    vague_term=None,
                    **_legacy_quote_fields([]),  # type: ignore[arg-type]
                )
            )

    # 4. Detect conflicts and non-conflict rules deterministically across original_text and client_answers
    conflicts = _detect_conflicts(
        original_text,
        all_answers,
        param_map,
        prev_conflicts,
        merged_findings=merged_findings,
        prev_ordinary=prev_ordinary,
    )
    merged_findings.extend(conflicts)

    sanitized_findings = [
        f.model_copy(update={"reason": _sanitize_client_reason(f.reason, param_map)})
        for f in merged_findings
    ]

    return sanitized_findings, out_warnings
