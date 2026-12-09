"""Comprehensive unit tests for Stage 2 Parameter Selector and Stage 5 Validator."""

from __future__ import annotations

from app.pipeline.parameter_selector import select_parameters
from app.pipeline.validator import find_quote_offsets, validate_findings
from app.schemas.analysis import ClientAnswer, Evidence, Finding, ResolutionEvent, ResolutionMetadata


def test_parameter_selector_supported_website() -> None:
    specs = select_parameters("Website", 0.92)
    assert len(specs) == 16
    assert all(s.applicability == "Applicable" for s in specs)


def test_parameter_selector_unsupported_project_type() -> None:
    specs = select_parameters("Mobile App", 0.90)
    assert len(specs) == 16
    assert all(s.applicability == "Not Applicable" for s in specs)


def test_exact_quote_verification_and_offsets() -> None:
    text = "We need a marketing website for our bakery."
    located = find_quote_offsets("marketing website", text)
    assert located is not None
    matched, start, end = located
    assert matched == "marketing website"
    assert text[start:end] == "marketing website"


def test_reject_unsupported_confirmed_and_unclear() -> None:
    text = "I need a local bakery website."
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            quote="local bakery website",
            reason="Explicitly requested.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="budget",
            label="Budget",
            status="Confirmed",
            quote="$10,000 budget",
            reason="Hallucinated budget.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Unclear",
            quote="launch next Tuesday",
            reason="Hallucinated timeline.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    validated, warnings = validate_findings(text, raw, specs)
    by_id = {f.parameter_id: f for f in validated if f.status != "Conflict"}

    assert by_id["website_type"].status == "Confirmed"
    assert by_id["website_type"].quote == "local bakery website"
    assert by_id["website_type"].quote_start is not None
    # Rejected budget and timeline become Missing (because they are Applicable) with no quotes
    assert by_id["budget"].status == "Missing"
    assert by_id["budget"].quote is None
    assert by_id["timeline"].status == "Missing"
    assert by_id["timeline"].quote is None
    assert len(warnings) == 2


def test_vague_term_detection_and_context_exception() -> None:
    text = "We want a modern website that works on modern browsers."
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Confirmed",
            quote="modern website",
            reason="Client wants a modern look.",
            priority="Important",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="responsive_requirements",
            label="Responsive Requirements",
            status="Confirmed",
            quote="modern browsers",
            reason="Browser compatibility.",
            priority="Important",
            applicability="Applicable",
        ),
    ]

    validated, _ = validate_findings(text, raw, specs)
    by_id = {f.parameter_id: f for f in validated}

    assert by_id["design_direction"].status == "Unclear"
    assert by_id["design_direction"].vague_term == "modern"
    assert by_id["responsive_requirements"].status == "Confirmed"
    assert by_id["responsive_requirements"].vague_term is None


def test_conflict_detection_preserves_both_quotes() -> None:
    text = "We need no login and no checkout, but customers must have user login and Stripe payments."
    specs = select_parameters("Website", 0.9)
    validated, _ = validate_findings(text, [], specs)

    conflicts = [f for f in validated if f.status == "Conflict"]
    assert len(conflicts) >= 2
    for conflict in conflicts:
        assert conflict.quote is not None and conflict.quote_start is not None and conflict.quote_end is not None
        assert conflict.quote_2 is not None and conflict.quote_2_start is not None and conflict.quote_2_end is not None
        assert text[conflict.quote_start:conflict.quote_end] == conflict.quote
        assert text[conflict.quote_2_start:conflict.quote_2_end] == conflict.quote_2


def test_duplicate_finding_merging() -> None:
    text = "We need a contact form and a blog section on the website."
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="features",
            label="Features",
            status="Confirmed",
            quote="contact form",
            reason="Needs contact form.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="features",
            label="Features",
            status="Confirmed",
            quote="blog section",
            reason="Needs blog.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    validated, _ = validate_findings(text, raw, specs)
    feature_findings = [f for f in validated if f.parameter_id == "features"]
    assert len(feature_findings) == 1
    assert feature_findings[0].quote == "contact form"
    assert feature_findings[0].quote_2 == "blog section"


def test_llm_conflict_status_is_rejected() -> None:
    text = "We need a simple portfolio website."
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Conflict",
            quote="simple portfolio website",
            reason="LLM tried to emit Conflict.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]

    validated, warnings = validate_findings(text, raw, specs)
    assert all(f.status != "Conflict" for f in validated)
    assert any("Conflict" in w for w in warnings)


def test_evidence_source_attribution_and_per_source_offsets() -> None:
    text = "I need an e-commerce website."
    answers = [
        ClientAnswer(answer_id="ans_tl_1", parameter_id="timeline", text="Launch in 6 weeks"),
    ]
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            quote="e-commerce website",
            reason="Stated in request.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Confirmed",
            quote="Launch in 6 weeks",
            reason="Stated in clarification.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    validated, warnings = validate_findings(text, raw, specs, client_answers=answers)
    assert warnings == []
    by_id = {f.parameter_id: f for f in validated}

    wt = by_id["website_type"]
    assert wt.finding_id == "finding:website_type"
    assert len(wt.evidence) == 1
    assert wt.evidence[0].source == "original_request"
    assert wt.evidence[0].source_id == "original_request"
    assert text[wt.evidence[0].quote_start : wt.evidence[0].quote_end] == "e-commerce website"
    assert wt.quote == "e-commerce website"
    assert wt.quote_start == wt.evidence[0].quote_start
    assert wt.quote_end == wt.evidence[0].quote_end

    tl = by_id["timeline"]
    assert tl.finding_id == "finding:timeline"
    assert len(tl.evidence) == 1
    assert tl.evidence[0].source == "client_answer"
    assert tl.evidence[0].source_id == "ans_tl_1"
    assert tl.evidence[0].quote_start == 0
    assert tl.evidence[0].quote_end == len("Launch in 6 weeks")
    assert tl.quote == "Launch in 6 weeks"
    assert tl.quote_start == 0


def test_multiple_client_answers_for_same_parameter() -> None:
    text = "We need a company website."
    answers = [
        ClientAnswer(answer_id="ans_f1", parameter_id="features", text="Include contact form"),
        ClientAnswer(answer_id="ans_f2", parameter_id="features", text="Include blog section"),
        ClientAnswer(answer_id="ans_f3", parameter_id="features", text="Include newsletter signup"),
    ]
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="features",
            label="Features",
            status="Confirmed",
            quote="contact form",
            reason="Needs contact form.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="features",
            label="Features",
            status="Confirmed",
            quote="blog section",
            reason="Needs blog.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="features",
            label="Features",
            status="Confirmed",
            quote="newsletter signup",
            reason="Needs newsletter.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    validated, _ = validate_findings(text, raw, specs, client_answers=answers)
    features = next(f for f in validated if f.parameter_id == "features")
    assert len(features.evidence) == 3
    assert [ev.source_id for ev in features.evidence] == ["ans_f1", "ans_f2", "ans_f3"]
    # Dual-written legacy fields mirror evidence[0..1]
    assert features.quote == "contact form"
    assert features.quote_2 == "blog section"


def test_legacy_quote_migration_unambiguous_and_ambiguous() -> None:
    text = "We need a bakery website with online payments."
    answers = [
        ClientAnswer(answer_id="ans_pay", parameter_id="payment_gateway", text="We need online payments via Stripe."),
    ]
    specs = select_parameters("Website", 0.9)
    prev = [
        # Unambiguous: only in original_text
        Finding(
            finding_id="legacy-wt-id",
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            quote="bakery website",
            reason="From pass 1.",
            priority="Blocker",
            applicability="Applicable",
        ),
        # Ambiguous: "online payments" appears in BOTH original_text and ans_pay without offsets
        Finding(
            finding_id="legacy-pay-id",
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Confirmed",
            quote="online payments",
            reason="From pass 1.",
            priority="Important",
            applicability="Applicable",
        ),
    ]

    validated, warnings = validate_findings(
        text, [], specs, client_answers=answers, previous_findings=prev
    )
    by_id = {f.parameter_id: f for f in validated if f.status != "Conflict"}

    # Unambiguous legacy quote migrated and revalidated; finding_id preserved
    assert by_id["website_type"].finding_id == "legacy-wt-id"
    assert by_id["website_type"].status == "Confirmed"
    assert len(by_id["website_type"].evidence) == 1
    assert by_id["website_type"].evidence[0].source == "original_request"

    # Ambiguous legacy quote rejected with warning -> reopened as Missing
    assert by_id["payment_gateway"].finding_id == "legacy-pay-id"
    assert by_id["payment_gateway"].status == "Missing"
    assert by_id["payment_gateway"].evidence == []
    assert by_id["payment_gateway"].resolution is not None
    assert by_id["payment_gateway"].resolution.state == "reopened"
    assert any("ambiguous legacy quote" in w.lower() for w in warnings)


def test_historical_client_answer_missing_revalidates_and_reopens() -> None:
    text = "We need a bakery website."
    specs = select_parameters("Website", 0.9)
    prev = [
        Finding(
            finding_id="finding:timeline",
            parameter_id="timeline",
            label="Timeline",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_old_timeline",
                    quote="Launch in 6 weeks",
                    quote_start=0,
                    quote_end=17,
                )
            ],
            resolution=ResolutionMetadata(
                state="resolved",
                history=[
                    ResolutionEvent(
                        previous_status="Missing",
                        new_status="Confirmed",
                        source="client_answer",
                        source_id="ans_old_timeline",
                        evidence_index=0,
                        explanation="Resolved in pass 2.",
                    )
                ],
            ),
            reason="Confirmed in pass 2.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]

    # Caller omits ans_old_timeline -> previous evidence cannot be verified -> reopened as Missing
    validated, warnings = validate_findings(
        text, [], specs, client_answers=[], previous_findings=prev
    )
    tl = next(f for f in validated if f.parameter_id == "timeline")
    assert tl.finding_id == "finding:timeline"
    assert tl.status == "Missing"
    assert tl.evidence == []
    assert tl.resolution is not None
    assert tl.resolution.state == "reopened"
    assert len(tl.resolution.history) == 2
    assert tl.resolution.history[-1].source == "validator"
    assert tl.resolution.history[-1].previous_status == "Confirmed"
    assert tl.resolution.history[-1].new_status == "Missing"
    assert any("ans_old_timeline" in w for w in warnings)


def test_resolution_transitions_and_vague_answer_stays_unresolved() -> None:
    text = "We need a bakery website."
    specs = select_parameters("Website", 0.9)
    prev = [
        Finding(
            finding_id="custom-tl-id",
            parameter_id="timeline",
            label="Timeline",
            status="Missing",
            reason="Not specified.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            finding_id="custom-design-id",
            parameter_id="design_direction",
            label="Design Direction",
            status="Missing",
            reason="Not specified.",
            priority="Important",
            applicability="Applicable",
        ),
    ]
    answers = [
        ClientAnswer(answer_id="ans_tl", parameter_id="timeline", text="Launch on July 1"),
        ClientAnswer(answer_id="ans_design", parameter_id="design_direction", text="Make it modern"),
    ]
    raw = [
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Confirmed",
            quote="Launch on July 1",
            reason="Client confirmed target date.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Confirmed",
            quote="modern",
            reason="Client gave aesthetic preference.",
            priority="Important",
            applicability="Applicable",
        ),
    ]

    validated, _ = validate_findings(
        text, raw, specs, client_answers=answers, previous_findings=prev
    )
    by_id = {f.parameter_id: f for f in validated}

    tl = by_id["timeline"]
    assert tl.finding_id == "custom-tl-id"
    assert tl.status == "Confirmed"
    assert tl.resolution is not None
    assert tl.resolution.state == "resolved"
    assert len(tl.resolution.history) == 1
    assert tl.resolution.history[0].source == "client_answer"
    assert tl.resolution.history[0].source_id == "ans_tl"
    assert tl.resolution.history[0].evidence_index == 0

    design = by_id["design_direction"]
    assert design.finding_id == "custom-design-id"
    assert design.status == "Unclear"
    assert design.vague_term == "modern"
    assert design.resolution is not None
    assert design.resolution.state == "unresolved"


def test_conflict_across_request_and_client_answer_has_deterministic_id() -> None:
    text = "We need a simple site with no login."
    answers = [
        ClientAnswer(answer_id="ans_auth", parameter_id="user_authentication", text="Customers need a member portal."),
    ]
    specs = select_parameters("Website", 0.9)

    validated_a, _ = validate_findings(text, [], specs, client_answers=answers)
    validated_b, _ = validate_findings(
        text,
        [
            Finding(
                parameter_id="website_type",
                label="Website Type",
                status="Confirmed",
                quote="simple site",
                reason="Type stated.",
                priority="Blocker",
                applicability="Applicable",
            )
        ],
        specs,
        client_answers=answers,
    )

    conflicts_a = [f for f in validated_a if f.status == "Conflict"]
    conflicts_b = [f for f in validated_b if f.status == "Conflict"]
    assert len(conflicts_a) == 1
    assert len(conflicts_b) == 1
    assert conflicts_a[0].finding_id == "conflict:no_login_vs_auth_required"
    assert conflicts_b[0].finding_id == conflicts_a[0].finding_id
    assert conflicts_a[0].evidence[0].source == "original_request"
    assert conflicts_a[0].evidence[1].source == "client_answer"
    assert conflicts_a[0].evidence[1].source_id == "ans_auth"


def test_client_answer_clarification_supersedes_original_unclear() -> None:
    text = "We need a website with online payments and a modern look."
    specs = select_parameters("Website", 0.9)
    answers = [
        ClientAnswer(
            answer_id="ans_pay_stripe",
            parameter_id="payment_gateway",
            text="Use Stripe for customer checkout.",
        )
    ]
    prev = [
        Finding(
            finding_id="finding:payment_gateway",
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Unclear",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote="online payments",
                    quote_start=26,
                    quote_end=41,
                )
            ],
            reason="Payment provider not specified.",
            priority="Important",
            applicability="Applicable",
        )
    ]
    raw = [
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Unclear",
            quote="online payments",
            reason="Payment provider not specified.",
            priority="Important",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Confirmed",
            quote="Stripe",
            reason="Client confirmed Stripe.",
            priority="Important",
            applicability="Applicable",
        ),
    ]

    validated, _ = validate_findings(
        text, raw, specs, client_answers=answers, previous_findings=prev
    )
    pg = next(f for f in validated if f.parameter_id == "payment_gateway" and f.status != "Conflict")
    assert pg.status == "Confirmed"
    assert pg.vague_term is None
    assert [(ev.source, ev.quote) for ev in pg.evidence] == [
        ("client_answer", "Stripe"),
        ("original_request", "online payments"),
    ]
    assert pg.resolution is not None
    assert pg.resolution.state == "resolved"
    assert pg.resolution.history[-1].previous_status == "Unclear"
    assert pg.resolution.history[-1].new_status == "Confirmed"
    assert pg.resolution.history[-1].source == "client_answer"
    assert pg.resolution.history[-1].source_id == "ans_pay_stripe"


def test_vague_or_unverified_client_answer_does_not_upgrade_unclear() -> None:
    text = "We want a nice layout and online payments."
    specs = select_parameters("Website", 0.9)
    answers = [
        ClientAnswer(
            answer_id="ans_design_vague",
            parameter_id="design_direction",
            text="Make it look modern.",
        ),
        ClientAnswer(
            answer_id="ans_pay_other",
            parameter_id="payment_gateway",
            text="I will confirm later.",
        ),
    ]
    raw = [
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Unclear",
            quote="nice layout",
            reason="Subjective design.",
            priority="Important",
            applicability="Applicable",
        ),
        # LLM marked Confirmed, but quote contains vague term 'modern'
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Confirmed",
            quote="modern",
            reason="Clarified design.",
            priority="Important",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Unclear",
            quote="online payments",
            reason="Provider missing.",
            priority="Important",
            applicability="Applicable",
        ),
        # Unverified hallucinated quote not present in client answer
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Confirmed",
            quote="PayPal",
            reason="Hallucinated PayPal.",
            priority="Important",
            applicability="Applicable",
        ),
    ]

    validated, warnings = validate_findings(text, raw, specs, client_answers=answers)
    by_id = {f.parameter_id: f for f in validated if f.status != "Conflict"}

    assert by_id["design_direction"].status == "Unclear"
    assert by_id["design_direction"].vague_term == "modern"
    assert by_id["payment_gateway"].status == "Unclear"
    assert all(ev.quote != "PayPal" for ev in by_id["payment_gateway"].evidence)
    assert any("PayPal" in w or "payment_gateway" in w for w in warnings)


def test_conflict_matching_exact_id_sorted_pair_and_no_single_param_false_match() -> None:
    text = "We want no checkout, or actually accept payments with Stripe."
    specs = select_parameters("Website", 0.9)

    prior_event = ResolutionEvent(
        previous_status="Missing",
        new_status="Conflict",
        source="conflict_rule",
        source_id="no_payments_vs_online_checkout",
        evidence_index=None,
        explanation="Initial conflict.",
    )

    # 1. Exact conflict ID match preserves history
    prev_exact = [
        Finding(
            finding_id="conflict:no_payments_vs_online_checkout",
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Conflict",
            resolution=ResolutionMetadata(state="unresolved", history=[prior_event]),
            reason="Initial conflict.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]
    res_exact, _ = validate_findings(text, [], specs, previous_findings=prev_exact)
    conflict_exact = next(f for f in res_exact if f.status == "Conflict")
    assert conflict_exact.finding_id == "conflict:no_payments_vs_online_checkout"
    assert conflict_exact.resolution is not None
    assert len(conflict_exact.resolution.history) == 1

    # 2. Sorted parameter pair match preserves ID and history
    prev_pair = [
        Finding(
            finding_id="conflict:payment_gateway:payment_gateway",
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Conflict",
            resolution=ResolutionMetadata(state="unresolved", history=[prior_event]),
            reason="Pair conflict.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]
    res_pair, _ = validate_findings(text, [], specs, previous_findings=prev_pair)
    conflict_pair = next(f for f in res_pair if f.status == "Conflict")
    assert conflict_pair.finding_id == "conflict:payment_gateway:payment_gateway"
    assert conflict_pair.resolution is not None
    assert len(conflict_pair.resolution.history) == 1

    # 3. Different conflict sharing only one parameter ('payment_gateway') must NOT match
    prev_unrelated = [
        Finding(
            finding_id="conflict:other_payment_only_rule",
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Conflict",
            resolution=ResolutionMetadata(state="unresolved", history=[prior_event]),
            reason="Different payment_gateway conflict.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]
    res_unrelated, _ = validate_findings(text, [], specs, previous_findings=prev_unrelated)
    conflict_unrelated = next(f for f in res_unrelated if f.status == "Conflict")
    assert conflict_unrelated.finding_id == "conflict:no_payments_vs_online_checkout"
    assert conflict_unrelated.resolution is None


def test_generates_conflict_flag_controls_conflict_vs_unclear(monkeypatch) -> None:
    from app.pipeline import validator as validator_mod

    synthetic_rules = {
        "version": "test",
        "conflict_pairs": [
            {
                "id": "synthetic_true_conflict",
                "description": "True conflict rule",
                "generates_conflict": True,
                "parameter_a": "hosting_and_deployment",
                "keywords_a": ["self-hosted"],
                "parameter_b": "hosting_and_deployment",
                "keywords_b": ["managed cloud"],
                "reason": "Contradictory hosting expectations.",
            },
            {
                "id": "synthetic_false_concern",
                "description": "Non-conflict concern rule",
                "issue_type": "feasibility_concern",
                "generates_conflict": False,
                "parameter_a": "maintenance",
                "keywords_a": ["zero maintenance"],
                "parameter_b": "features",
                "keywords_b": ["live chat"],
                "reason": "Feasibility concern requiring clarification.",
            },
        ],
        "payment_separation": {
            "freelancer_billing_phrases": [],
            "customer_gateway_phrases": [],
        },
        "status_rules": {
            "vague_term_forces_unclear": True,
            "allow_llm_conflict": False,
            "unresolved_brief_value": "To be confirmed",
        },
    }
    monkeypatch.setattr(validator_mod, "load_kb_file", lambda fn: synthetic_rules if fn == "validation_rules.json" else {"vague_terms": []})

    text = "We want self-hosted and managed cloud hosting with zero maintenance and live chat."
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="maintenance",
            label="Maintenance",
            status="Confirmed",
            quote="zero maintenance",
            reason="Client asked for zero maintenance.",
            priority="Optional",
            applicability="Applicable",
        )
    ]

    validated, _ = validate_findings(text, raw, specs)
    conflicts = [f for f in validated if f.status == "Conflict"]
    assert len(conflicts) == 1
    assert conflicts[0].finding_id == "conflict:synthetic_true_conflict"

    maint = next(f for f in validated if f.parameter_id == "maintenance" and f.status != "Conflict")
    assert maint.status == "Unclear"
    assert "Feasibility concern requiring clarification." in maint.reason
    assert len(maint.evidence) == 2


def test_feasibility_concern_rules_do_not_produce_conflict() -> None:
    text = (
        "We have a cheap budget under $500 and want it asap for a multi-vendor marketplace "
        "with erp integration."
    )
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="budget",
            label="Budget",
            status="Confirmed",
            quote="under $500",
            reason="Client stated budget.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Confirmed",
            quote="asap",
            reason="Client stated timeline.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    validated, _ = validate_findings(text, raw, specs)
    assert all(f.status != "Conflict" for f in validated)
    by_id = {f.parameter_id: f for f in validated}
    assert by_id["budget"].status == "Unclear"
    assert by_id["timeline"].status == "Unclear"


def test_conflict_resolved_to_confirmed_by_clarifying_client_answer() -> None:
    text = "We need a website with no login, and customers also need user login."
    specs = select_parameters("Website", 0.9)

    pass1, _ = validate_findings(text, [], specs)
    conflict = next(f for f in pass1 if f.status == "Conflict")
    assert conflict.finding_id == "conflict:no_login_vs_auth_required"

    # Unrelated answer must NOT resolve the conflict
    unrelated_answers = [
        ClientAnswer(answer_id="ans_budget", parameter_id="budget", text="$5,000 fixed budget.")
    ]
    unrelated_raw = [
        Finding(
            parameter_id="budget",
            label="Budget",
            status="Confirmed",
            quote="$5,000 fixed budget",
            reason="Budget confirmed.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]
    pass_unrelated, _ = validate_findings(
        text,
        unrelated_raw,
        specs,
        client_answers=unrelated_answers,
        previous_findings=pass1,
    )
    assert any(f.status == "Conflict" and f.finding_id == "conflict:no_login_vs_auth_required" for f in pass_unrelated)

    # Clarifying client_answer explicitly resolving contradiction resolves Conflict -> Confirmed
    answers = [
        ClientAnswer(
            answer_id="ans_auth_resolve",
            parameter_id="user_authentication",
            text="Confirmed: require user accounts and user login for customers.",
        )
    ]
    raw_resolve = [
        Finding(
            parameter_id="user_authentication",
            label="User Authentication",
            status="Confirmed",
            quote="require user accounts and user login for customers",
            reason="Client clarified auth is required.",
            priority="Important",
            applicability="Applicable",
        )
    ]
    pass2, _ = validate_findings(
        text,
        raw_resolve,
        specs,
        client_answers=answers,
        previous_findings=pass1,
    )
    assert all(f.status != "Conflict" for f in pass2)
    auth = next(f for f in pass2 if f.parameter_id == "user_authentication")
    assert auth.status == "Confirmed"
    assert auth.resolution is not None
    assert auth.resolution.state == "resolved"
    assert any(
        ev.previous_status == "Conflict"
        and ev.new_status == "Confirmed"
        and ev.source == "client_answer"
        and ev.source_id == "ans_auth_resolve"
        for ev in auth.resolution.history
    )
    assert any(ev.source == "original_request" for ev in auth.evidence)
    assert auth.evidence[0].source == "client_answer"

    # Contradictory client answers must remain Conflict
    contradictory_answers = [
        ClientAnswer(answer_id="ans_a", parameter_id="user_authentication", text="No login needed."),
        ClientAnswer(answer_id="ans_b", parameter_id="user_authentication", text="Require user login."),
    ]
    pass_contradictory, _ = validate_findings(
        text,
        raw_resolve,
        specs,
        client_answers=contradictory_answers,
        previous_findings=pass1,
    )
    assert any(f.status == "Conflict" for f in pass_contradictory)


def test_undecided_payment_provider_regression_and_client_answer_resolution() -> None:
    from app.pipeline.brief_generator import TO_BE_CONFIRMED, generate_brief

    specs = select_parameters("Website", 0.9)
    text = (
        "We need a website for our fitness studio. "
        "We want to accept payments, but we have not decided which payment provider to use."
    )
    quote = "We want to accept payments, but we have not decided which payment provider to use."
    start = text.index(quote)
    end = start + len(quote)

    # Pass 1: Even if Stage 4 optimistically marks Confirmed, validator must downgrade to Unclear
    raw_pass1 = [
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=quote,
                    quote_start=start,
                    quote_end=end,
                )
            ],
            quote=quote,
            quote_start=start,
            quote_end=end,
            reason="Client wants to accept payments.",
            priority="Optional",
            applicability="Applicable",
        )
    ]
    pass1, _ = validate_findings(text, raw_pass1, specs)
    pg1 = next(f for f in pass1 if f.parameter_id == "payment_gateway")
    assert pg1.status == "Unclear"
    assert pg1.evidence[0].source == "original_request"
    assert pg1.evidence[0].source_id == "original_request"
    assert pg1.evidence[0].quote == quote
    assert text[pg1.evidence[0].quote_start:pg1.evidence[0].quote_end] == quote

    brief1 = generate_brief("Website", pass1)
    assert brief1.payment_gateway == TO_BE_CONFIRMED

    # Pass 2: Client answer specifies Razorpay -> Confirmed & brief uses only resolving evidence
    answer_text = "Use Razorpay. Customers should pay online when booking."
    ans = ClientAnswer(
        answer_id="ans_payment_1",
        parameter_id="payment_gateway",
        text=answer_text,
    )
    raw_pass2 = [
        raw_pass1[0],
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_payment_1",
                    quote="Use Razorpay",
                    quote_start=0,
                    quote_end=len("Use Razorpay"),
                )
            ],
            quote="Use Razorpay",
            quote_start=0,
            quote_end=len("Use Razorpay"),
            reason="Client selected Razorpay.",
            priority="Optional",
            applicability="Applicable",
        ),
    ]
    pass2, _ = validate_findings(
        text, raw_pass2, specs, client_answers=[ans], previous_findings=pass1
    )
    pg2 = next(f for f in pass2 if f.parameter_id == "payment_gateway")
    assert pg2.status == "Confirmed"
    assert [(ev.source, ev.source_id, ev.quote) for ev in pg2.evidence] == [
        ("client_answer", "ans_payment_1", "Use Razorpay"),
        ("original_request", "original_request", quote),
    ]
    assert pg2.resolution is not None
    assert pg2.resolution.state == "resolved"
    assert pg2.resolution.history[-1].previous_status == "Unclear"
    assert pg2.resolution.history[-1].new_status == "Confirmed"
    assert pg2.resolution.history[-1].source == "client_answer"
    assert pg2.resolution.history[-1].source_id == "ans_payment_1"

    brief2 = generate_brief("Website", pass2)
    assert brief2.payment_gateway == "Use Razorpay"
    assert "not decided" not in brief2.payment_gateway.lower()


def test_previous_findings_multiple_entries_and_historical_evidence_preservation() -> None:
    specs = select_parameters("Website", 0.9)
    text = "We need online booking for classes, and undecided payment setup."
    booking_q = "online booking for classes"
    b_start = text.index(booking_q)
    b_end = b_start + len(booking_q)

    # 1. Multiple previous findings on one parameter (e.g. features) with raw=[] -> both preserved & deduped
    ans_feat = ClientAnswer(
        answer_id="ans_feat_prev",
        parameter_id="features",
        text="Add waiting list notifications.",
    )
    prev_multi = [
        Finding(
            finding_id="finding:features",
            parameter_id="features",
            label="Features",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=booking_q,
                    quote_start=b_start,
                    quote_end=b_end,
                )
            ],
            reason="Initial booking feature.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            finding_id="finding:features",
            parameter_id="features",
            label="Features",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_feat_prev",
                    quote="Add waiting list notifications.",
                    quote_start=0,
                    quote_end=len("Add waiting list notifications."),
                ),
                # Overlapping original_request evidence to test deduplication
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=booking_q,
                    quote_start=b_start,
                    quote_end=b_end,
                ),
            ],
            resolution=ResolutionMetadata(
                state="resolved",
                history=[
                    ResolutionEvent(
                        previous_status="Unclear",
                        new_status="Confirmed",
                        source="client_answer",
                        source_id="ans_feat_prev",
                        evidence_index=0,
                        explanation="Added feature detail.",
                    )
                ],
            ),
            reason="Follow-up feature.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    carried_res, _ = validate_findings(
        text, [], specs, client_answers=[ans_feat], previous_findings=prev_multi
    )
    feat = next(f for f in carried_res if f.parameter_id == "features")
    assert feat.finding_id == "finding:features"
    assert feat.status == "Confirmed"
    assert [(ev.source, ev.source_id, ev.quote) for ev in feat.evidence] == [
        ("original_request", "original_request", booking_q),
        ("client_answer", "ans_feat_prev", "Add waiting list notifications."),
    ]
    assert feat.resolution is not None
    assert feat.resolution.state == "resolved"
    assert len(feat.resolution.history) == 1

    # 2. Current pass emits ONLY client_answer finding (omits original_request) -> historical original_request kept
    pay_q = "undecided payment setup"
    p_start = text.index(pay_q)
    p_end = p_start + len(pay_q)
    prev_pg = [
        Finding(
            finding_id="custom-pg-id",
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Unclear",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=pay_q,
                    quote_start=p_start,
                    quote_end=p_end,
                )
            ],
            reason="Payment provider undecided.",
            priority="Optional",
            applicability="Applicable",
        )
    ]
    ans_pg = ClientAnswer(
        answer_id="ans_pg_only",
        parameter_id="payment_gateway",
        text="Use Stripe checkout.",
    )
    raw_client_only = [
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_pg_only",
                    quote="Use Stripe checkout.",
                    quote_start=0,
                    quote_end=len("Use Stripe checkout."),
                )
            ],
            reason="Client chose Stripe.",
            priority="Optional",
            applicability="Applicable",
        )
    ]
    resolved_res, _ = validate_findings(
        text,
        raw_client_only,
        specs,
        client_answers=[ans_pg],
        previous_findings=prev_pg,
    )
    pg = next(f for f in resolved_res if f.parameter_id == "payment_gateway")
    assert pg.finding_id == "custom-pg-id"
    assert pg.status == "Confirmed"
    assert [(ev.source, ev.source_id, ev.quote) for ev in pg.evidence] == [
        ("client_answer", "ans_pg_only", "Use Stripe checkout."),
        ("original_request", "original_request", pay_q),
    ]
    assert pg.resolution is not None
    assert pg.resolution.state == "resolved"
    assert pg.resolution.history[-1].source == "client_answer"
    assert pg.resolution.history[-1].source_id == "ans_pg_only"
    assert pg.resolution.history[-1].evidence_index == 0


def test_conflict_detection_scopes_client_answers_to_relevant_parameters() -> None:
    specs = select_parameters("Website", 0.9)
    # Unrelated integrations answer mentions "user login" and "online payments", which match
    # conflict keywords for user_authentication / features / payment_gateway, but integrations
    # is unrelated to those conflict rules and must NOT trigger false conflicts.
    text = "We need a static site with no login and no payments."
    unrelated_answers = [
        ClientAnswer(
            answer_id="ans_int_noise",
            parameter_id="integrations",
            text="Keep CRM free; maybe later we research external APIs without user login or online payments.",
        ),
        ClientAnswer(
            answer_id="ans_notes_tl",
            parameter_id="timeline",
            text="No checkout launch needed before June; separate phase handles shopping cart research.",
        ),
    ]

    no_false_conflict, _ = validate_findings(
        text, [], specs, client_answers=unrelated_answers
    )
    assert [f for f in no_false_conflict if f.status == "Conflict"] == []

    # Relevant contradictory answer on user_authentication MUST trigger Conflict with exact source_ids
    relevant_contradiction = [
        *unrelated_answers,
        ClientAnswer(
            answer_id="ans_auth_portal",
            parameter_id="user_authentication",
            text="Members need a member portal with login.",
        ),
    ]
    with_conflict, _ = validate_findings(
        text, [], specs, client_answers=relevant_contradiction
    )
    conflicts = [f for f in with_conflict if f.status == "Conflict"]
    assert len(conflicts) == 1
    assert conflicts[0].finding_id == "conflict:no_login_vs_auth_required"
    assert [(ev.source, ev.source_id) for ev in conflicts[0].evidence] == [
        ("original_request", "original_request"),
        ("client_answer", "ans_auth_portal"),
    ]

    # Resolving client_answer on user_authentication resolves the conflict cleanly even with unrelated noise
    text_in_req = "We need a website with no login, plus a member portal."
    pass1_conflicts, _ = validate_findings(text_in_req, [], specs)
    assert len([f for f in pass1_conflicts if f.status == "Conflict"]) == 1

    resolving_ans = ClientAnswer(
        answer_id="ans_auth_resolve",
        parameter_id="user_authentication",
        text="Require user login for members only.",
    )
    raw_resolve = [
        Finding(
            parameter_id="user_authentication",
            label="User Authentication",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_auth_resolve",
                    quote="Require user login for members only.",
                    quote_start=0,
                    quote_end=len("Require user login for members only."),
                )
            ],
            reason="Clarified auth.",
            priority="Important",
            applicability="Applicable",
        )
    ]
    resolved_pass2, _ = validate_findings(
        text_in_req,
        raw_resolve,
        specs,
        client_answers=[*unrelated_answers, resolving_ans],
        previous_findings=pass1_conflicts,
    )
    assert [f for f in resolved_pass2 if f.status == "Conflict"] == []
    auth = next(f for f in resolved_pass2 if f.parameter_id == "user_authentication")
    assert auth.status == "Confirmed"
    assert auth.resolution is not None and auth.resolution.state == "resolved"


def test_validator_validates_vague_term_against_kb_quotes_case_and_multisource() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Build a website supporting modern browsers; need custom scope and launch unclear."
    mb_q = "modern browsers"
    cs_q = "custom scope"
    lu_q = "launch unclear"

    ans_asap = ClientAnswer(
        answer_id="ans_tl_asap",
        parameter_id="timeline",
        text="Deliver ASAP",
    )

    raw = [
        # 1. Valid KB term "modern" hit by context_exception ("modern browsers") -> cleared, Unclear kept
        Finding(
            parameter_id="responsive_requirements",
            label="Responsive Requirements",
            status="Unclear",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=mb_q,
                    quote_start=text.index(mb_q),
                    quote_end=text.index(mb_q) + len(mb_q),
                )
            ],
            reason="Unclear compatibility details.",
            priority="Important",
            applicability="Applicable",
            vague_term="modern",
        ),
        # 2. Unknown vague_term -> cleared, Unclear status kept intact (not invented)
        Finding(
            parameter_id="features",
            label="Features",
            status="Unclear",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=cs_q,
                    quote_start=text.index(cs_q),
                    quote_end=text.index(cs_q) + len(cs_q),
                )
            ],
            reason="Custom scope ambiguous.",
            priority="Blocker",
            applicability="Applicable",
            vague_term="nonexistent_kb_term",
        ),
        # 3. Valid KB term "fast" absent from quote -> cleared, Unclear kept
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Unclear",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=lu_q,
                    quote_start=text.index(lu_q),
                    quote_end=text.index(lu_q) + len(lu_q),
                )
            ],
            reason="Needs clarification.",
            priority="Blocker",
            applicability="Applicable",
            vague_term="fast",
        ),
        # 4. Multiple source evidence items with case mismatch ("asap" vs "ASAP") -> canonical "ASAP"
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Unclear",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=lu_q,
                    quote_start=text.index(lu_q),
                    quote_end=text.index(lu_q) + len(lu_q),
                ),
                Evidence(
                    source="client_answer",
                    source_id="ans_tl_asap",
                    quote="Deliver ASAP",
                    quote_start=0,
                    quote_end=len("Deliver ASAP"),
                ),
            ],
            reason="Still urgent/unclear.",
            priority="Blocker",
            applicability="Applicable",
            vague_term="asap",
        ),
    ]

    validated, _ = validate_findings(text, raw, specs, client_answers=[ans_asap])
    by_param = {f.parameter_id: f for f in validated}

    assert by_param["responsive_requirements"].status == "Unclear"
    assert by_param["responsive_requirements"].vague_term is None

    assert by_param["features"].status == "Unclear"
    assert by_param["features"].vague_term is None

    assert by_param["website_type"].status == "Unclear"
    assert by_param["website_type"].vague_term is None

    assert by_param["timeline"].status == "Unclear"
    assert by_param["timeline"].vague_term == "ASAP"


def test_historical_resolved_client_answer_preserved_when_raw_emits_only_original_unclear() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Need a studio site launching next month."
    orig_q = "next month"
    o_start = text.index(orig_q)
    o_end = o_start + len(orig_q)

    ans_tl = ClientAnswer(
        answer_id="ans_tl_resolved",
        parameter_id="timeline",
        text="Launch on July 15, 2027.",
    )
    prior_event = ResolutionEvent(
        previous_status="Unclear",
        new_status="Confirmed",
        source="client_answer",
        source_id="ans_tl_resolved",
        evidence_index=0,
        explanation="Resolved in pass 2.",
    )
    prev_resolved = [
        Finding(
            finding_id="custom-tl-resolved",
            parameter_id="timeline",
            label="Timeline",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_tl_resolved",
                    quote="Launch on July 15, 2027.",
                    quote_start=0,
                    quote_end=len("Launch on July 15, 2027."),
                )
            ],
            resolution=ResolutionMetadata(state="resolved", history=[prior_event]),
            reason="Specific date provided.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]

    # Case A: New raw_findings emits ONLY Unclear original_request, omitting client_answer draft
    raw_orig_only = [
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Unclear",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=orig_q,
                    quote_start=o_start,
                    quote_end=o_end,
                )
            ],
            reason="Relative timeframe in original request.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]
    res_preserved, warn_a = validate_findings(
        text,
        raw_orig_only,
        specs,
        client_answers=[ans_tl],
        previous_findings=prev_resolved,
    )
    assert warn_a == []
    tl_a = next(f for f in res_preserved if f.parameter_id == "timeline")
    assert tl_a.finding_id == "custom-tl-resolved"
    assert tl_a.status == "Confirmed"
    assert tl_a.resolution is not None
    assert tl_a.resolution.state == "resolved"
    assert tl_a.resolution.history == [prior_event]
    assert [(ev.source, ev.source_id, ev.quote) for ev in tl_a.evidence] == [
        ("client_answer", "ans_tl_resolved", "Launch on July 15, 2027."),
        ("original_request", "original_request", orig_q),
    ]

    # Case B: Historical client_answer is absent -> invalid previous evidence dropped and finding reopens cleanly
    res_reopened, warn_b = validate_findings(
        text,
        raw_orig_only,
        specs,
        client_answers=[],
        previous_findings=prev_resolved,
    )
    assert any("ans_tl_resolved" in w for w in warn_b)
    tl_b = next(f for f in res_reopened if f.parameter_id == "timeline")
    assert tl_b.finding_id == "custom-tl-resolved"
    assert tl_b.status == "Unclear"
    assert tl_b.resolution is not None
    assert tl_b.resolution.state == "reopened"
    assert tl_b.resolution.history[-1].previous_status == "Confirmed"
    assert tl_b.resolution.history[-1].new_status == "Unclear"
    assert [(ev.source, ev.quote) for ev in tl_b.evidence] == [("original_request", orig_q)]

    # Case C: Replaced/updated vague answer ("ASAP") invalidates stale July 15 quote and does not override newer answer
    updated_vague_ans = ClientAnswer(
        answer_id="ans_tl_resolved",
        parameter_id="timeline",
        text="ASAP",
    )
    raw_new_unclear = [
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_tl_resolved",
                    quote="ASAP",
                    quote_start=0,
                    quote_end=4,
                )
            ],
            reason="Updated answer.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]
    res_stale, warn_c = validate_findings(
        text,
        raw_new_unclear,
        specs,
        client_answers=[updated_vague_ans],
        previous_findings=prev_resolved,
    )
    assert any("ans_tl_resolved" in w for w in warn_c)
    tl_c = next(f for f in res_stale if f.parameter_id == "timeline")
    assert tl_c.status == "Unclear"
    assert tl_c.vague_term == "ASAP"
    assert tl_c.resolution is not None and tl_c.resolution.state == "reopened"


def test_explicit_missing_vs_surviving_historical_evidence_precedence() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Build an e-commerce website with a modern look."
    wt_q = "e-commerce website"
    dd_q = "modern look"

    ans_tl = ClientAnswer(
        answer_id="ans_tl_valid",
        parameter_id="timeline",
        text="Launch on August 10.",
    )
    prev_findings = [
        Finding(
            finding_id="custom-tl-id",
            parameter_id="timeline",
            label="Timeline",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_tl_valid",
                    quote="Launch on August 10.",
                    quote_start=0,
                    quote_end=len("Launch on August 10."),
                )
            ],
            resolution=ResolutionMetadata(
                state="resolved",
                history=[
                    ResolutionEvent(
                        previous_status="Missing",
                        new_status="Confirmed",
                        source="client_answer",
                        source_id="ans_tl_valid",
                        evidence_index=0,
                        explanation="Confirmed in prior pass.",
                    )
                ],
            ),
            reason="Specific date confirmed.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            finding_id="custom-dd-id",
            parameter_id="design_direction",
            label="Design Direction",
            status="Unclear",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=dd_q,
                    quote_start=text.index(dd_q),
                    quote_end=text.index(dd_q) + len(dd_q),
                )
            ],
            reason="Subjective term 'modern'.",
            priority="Important",
            applicability="Applicable",
            vague_term="modern",
        ),
        Finding(
            finding_id="custom-wt-id",
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote=wt_q,
                    quote_start=text.index(wt_q),
                    quote_end=text.index(wt_q) + len(wt_q),
                )
            ],
            reason="Website type confirmed.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    # Case A & B: New raw_findings explicitly emits Missing while valid historical evidence survives
    raw_explicit_missing = [
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Missing",
            reason="Not mentioned in current snippet.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Missing",
            reason="Not mentioned in current snippet.",
            priority="Important",
            applicability="Applicable",
        ),
    ]
    res_valid, warn_valid = validate_findings(
        text,
        raw_explicit_missing,
        specs,
        client_answers=[ans_tl],
        previous_findings=prev_findings,
    )
    assert warn_valid == []
    by_param_valid = {f.parameter_id: f for f in res_valid}

    # Valid Confirmed historical evidence survives explicit Missing and keeps resolution history
    tl = by_param_valid["timeline"]
    assert tl.finding_id == "custom-tl-id"
    assert tl.status == "Confirmed"
    assert tl.evidence[0].quote == "Launch on August 10."
    assert tl.resolution is not None and tl.resolution.state == "resolved"
    assert "Not mentioned" not in tl.reason

    # Valid Unclear historical evidence stays Unclear (never promoted to Confirmed)
    dd = by_param_valid["design_direction"]
    assert dd.finding_id == "custom-dd-id"
    assert dd.status == "Unclear"
    assert dd.vague_term == "modern"
    assert dd.evidence[0].quote == dd_q
    assert "Not mentioned" not in dd.reason

    # Case C: When historical client_answer evidence fails revalidation, explicit Missing remains Missing (reopened)
    res_invalid, warn_invalid = validate_findings(
        text,
        [raw_explicit_missing[0]],
        specs,
        client_answers=[],
        previous_findings=[prev_findings[0]],
    )
    assert any("ans_tl_valid" in w for w in warn_invalid)
    tl_invalid = next(f for f in res_invalid if f.parameter_id == "timeline")
    assert tl_invalid.finding_id == "custom-tl-id"
    assert tl_invalid.status == "Missing"
    assert tl_invalid.evidence == []
    assert tl_invalid.resolution is not None and tl_invalid.resolution.state == "reopened"


def test_bakery_conflict_resolved_when_answer_selects_online_payments_with_simple_modifier() -> None:
    text = (
        "Hi! We need a modern e-commerce website for our local bakery with online payments "
        "and a daily pastry menu. Maybe let customers log in for loyalty points, but keep it "
        "a simple static site if possible. Looking to launch next month."
    )
    specs = select_parameters("Website", 0.9)

    pass1, _ = validate_findings(text, [], specs)
    assert all(f.status != "Conflict" for f in pass1)
    wt1 = next(f for f in pass1 if f.parameter_id == "website_type")
    assert wt1.status == "Unclear"
    assert len(wt1.evidence) >= 2

    ans_text = (
        "Prioritize online payments and ordering functionality. Customer login and loyalty points "
        "are optional and should be excluded from the initial version. The website should remain "
        "as simple as possible while supporting online payments."
    )
    ans = ClientAnswer(
        answer_id="ans_website_type_1",
        parameter_id="website_type",
        text=ans_text,
    )
    raw_pass2 = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_website_type_1",
                    quote=ans_text,
                    quote_start=0,
                    quote_end=len(ans_text),
                )
            ],
            reason="Client prioritized online payments and ordering.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]

    pass2, _ = validate_findings(
        text,
        raw_pass2,
        specs,
        client_answers=[ans],
        previous_findings=pass1,
    )

    assert all(f.status != "Conflict" for f in pass2)
    wt = next(f for f in pass2 if f.parameter_id == "website_type")
    assert wt.status == "Unclear"
    assert wt.vague_term == "simple"
    assert wt.finding_id == "finding:website_type"
    assert any(ev.source == "client_answer" and ev.source_id == "ans_website_type_1" for ev in wt.evidence)
    assert any(ev.source == "original_request" and ev.source_id == "original_request" for ev in wt.evidence)
    assert wt.resolution is not None
    assert wt.resolution.state == "unresolved"


def test_ambiguous_unclear_answer_does_not_resolve_conflict() -> None:
    text = (
        "We want online payments for our bakery, but keep it a simple static site if possible."
    )
    specs = select_parameters("Website", 0.9)
    pass1, _ = validate_findings(text, [], specs)
    wt1 = next(f for f in pass1 if f.parameter_id == "website_type")
    assert wt1.status == "Unclear"

    ans_text = "Make it a simple site and decide the details later."
    ans = ClientAnswer(
        answer_id="ans_wt_ambiguous",
        parameter_id="website_type",
        text=ans_text,
    )
    raw_pass2 = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Unclear",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_wt_ambiguous",
                    quote=ans_text,
                    quote_start=0,
                    quote_end=len(ans_text),
                )
            ],
            reason="Ambiguous simple site preference.",
            priority="Blocker",
            applicability="Applicable",
            vague_term="simple",
        )
    ]

    pass2, _ = validate_findings(
        text,
        raw_pass2,
        specs,
        client_answers=[ans],
        previous_findings=pass1,
    )
    wt2 = next(f for f in pass2 if f.parameter_id == "website_type")
    assert wt2.status == "Unclear"


def test_client_answer_selecting_static_site_and_rejecting_online_payments_resolves_conflict() -> None:
    text = (
        "We want online payments for our bakery, but keep it a simple static site if possible."
    )
    specs = select_parameters("Website", 0.9)
    pass1, _ = validate_findings(text, [], specs)
    assert next(f for f in pass1 if f.parameter_id == "website_type").status == "Unclear"

    ans_text = "Informational bakery showcase website only, no online payments or user login."
    ans = ClientAnswer(
        answer_id="ans_wt_static",
        parameter_id="website_type",
        text=ans_text,
    )
    raw_pass2 = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_wt_static",
                    quote=ans_text,
                    quote_start=0,
                    quote_end=len(ans_text),
                )
            ],
            reason="Client selected static informational site without payments.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]

    pass2, _ = validate_findings(
        text,
        raw_pass2,
        specs,
        client_answers=[ans],
        previous_findings=pass1,
    )
    assert all(f.status != "Conflict" for f in pass2)
    wt = next(f for f in pass2 if f.parameter_id == "website_type")
    assert wt.status == "Confirmed"
    assert wt.resolution is not None and wt.resolution.state == "resolved"
    assert any(ev.source == "client_answer" and ev.source_id == "ans_wt_static" for ev in wt.evidence)


def test_client_answer_supporting_both_contradictory_sides_keeps_conflict() -> None:
    text = (
        "We want online payments for our bakery, but keep it a simple static site if possible."
    )
    specs = select_parameters("Website", 0.9)
    pass1, _ = validate_findings(text, [], specs)
    assert next(f for f in pass1 if f.parameter_id == "website_type").status == "Unclear"

    ans_text = "Keep it a static site and also support online payments."
    ans = ClientAnswer(
        answer_id="ans_wt_both",
        parameter_id="website_type",
        text=ans_text,
    )
    raw_pass2 = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            evidence=[
                Evidence(
                    source="client_answer",
                    source_id="ans_wt_both",
                    quote=ans_text,
                    quote_start=0,
                    quote_end=len(ans_text),
                )
            ],
            reason="Client restated both conflicting requirements.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]

    pass2, _ = validate_findings(
        text,
        raw_pass2,
        specs,
        client_answers=[ans],
        previous_findings=pass1,
    )
    wt2 = next(f for f in pass2 if f.parameter_id == "website_type")
    assert wt2.status == "Unclear"


def test_sanitize_client_reason_removes_internal_parameter_ids() -> None:
    text = "We need online payments with Stripe."
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Confirmed",
            quote="online payments with Stripe",
            reason="The statement clearly indicates the website requires online payment functionality, which aligns with the 'payment_gateway' parameter.",
            priority="Important",
            applicability="Applicable",
        )
    ]
    validated, _ = validate_findings(text, raw, specs)
    pg = next(f for f in validated if f.parameter_id == "payment_gateway")
    assert "payment_gateway" not in pg.reason
    assert "parameter" not in pg.reason.lower()
    assert "The statement" not in pg.reason
    assert "online payment functionality" in pg.reason






