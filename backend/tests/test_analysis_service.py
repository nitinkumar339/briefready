"""Unit and lifecycle tests for orchestration in app.services.analysis_service."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.core.config import settings
from app.pipeline.classifier import ClassificationOutput
from app.pipeline.extractor import ExtractedStatement, ExtractionOutput
from app.pipeline.question_generator import QuestionGeneratorOutput
from app.pipeline.status_labeler import LabeledFindingDraft, StatusLabelerOutput
from app.schemas.analysis import (
    AnalysisResult,
    ClientAnswer,
    Evidence,
    Finding,
    Question,
    ResolutionEvent,
    ResolutionMetadata,
    TO_BE_CONFIRMED,
)
from app.services import analysis_service
from app.services.llm_client import LLMClient, LLMTimeoutError


def test_shared_http_client_reused_across_stages_and_closed_on_success(monkeypatch) -> None:
    created_clients: list[httpx.AsyncClient] = []
    request_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        request_paths.append(request.url.path)
        body = json.loads(request.content.decode("utf-8"))
        user_prompt = body["messages"][-1]["content"]

        if "Classify the project request" in user_prompt:
            content = json.dumps(
                {
                    "domain": "Software & Technology",
                    "project_type": "Website",
                    "confidence": 0.93,
                    "rationale": "Website request.",
                }
            )
        elif "Extract ONLY explicitly supported requirement statements" in user_prompt:
            if "Launch in 6 weeks" in user_prompt:
                content = json.dumps(
                    {
                        "statements": [
                            {
                                "parameter_id": "timeline",
                                "quote": "Launch in 6 weeks",
                                "quote_start": 0,
                                "quote_end": 17,
                                "summary": "6 weeks timeline.",
                            }
                        ]
                    }
                )
            else:
                content = json.dumps(
                    {
                        "statements": [
                            {
                                "parameter_id": "website_type",
                                "quote": "portfolio website",
                                "quote_start": 7,
                                "quote_end": 24,
                                "summary": "Portfolio website.",
                            }
                        ]
                    }
                )
        elif 'Assign a status ("Confirmed", "Unclear", or "Missing")' in user_prompt:
            if "Launch in 6 weeks" in user_prompt:
                content = json.dumps(
                    {
                        "findings": [
                            {
                                "statement_id": "stmt_1",
                                "status": "Confirmed",
                                "reason": "Confirmed timeline.",
                            }
                        ]
                    }
                )
            else:
                content = json.dumps(
                    {
                        "findings": [
                            {
                                "statement_id": "stmt_1",
                                "status": "Confirmed",
                                "reason": "Website type confirmed.",
                            }
                        ]
                    }
                )
        else:
            content = json.dumps({"questions": []})

        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    real_async_client_cls = httpx.AsyncClient
    transport = httpx.MockTransport(handler)

    def _tracked_async_client(*args, **kwargs):
        kwargs["transport"] = transport
        hc = real_async_client_cls(*args, **kwargs)
        created_clients.append(hc)
        return hc

    monkeypatch.setattr(analysis_service.httpx, "AsyncClient", _tracked_async_client)

    result = asyncio.run(
        analysis_service.analyze_project_request(
            text="Need a portfolio website.",
            client_answers=[
                ClientAnswer(answer_id="ans_tl", parameter_id="timeline", text="Launch in 6 weeks.")
            ],
        )
    )

    assert isinstance(result, AnalysisResult)
    # One shared AsyncClient created for all 5 LLM calls (Stage 1, 3, 4, ans 3, ans 4; Stage 6 uses KB defaults)
    assert len(created_clients) == 1
    assert len(request_paths) == 5
    assert created_clients[0].is_closed is True
    assert result.brief.website_type == "portfolio website"
    assert result.brief.timeline == "Launch in 6 weeks"


def test_shared_http_client_closed_on_stage_exception(monkeypatch) -> None:
    created_clients: list[httpx.AsyncClient] = []

    def failing_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        user_prompt = body["messages"][-1]["content"]
        if "Classify the project request" in user_prompt:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "domain": "Software & Technology",
                                "project_type": "Website",
                                "confidence": 0.9,
                                "rationale": "Website.",
                            }
                        ),
                    }
                },
            )
        raise httpx.ReadTimeout("Simulated timeout in Stage 3", request=request)

    real_async_client_cls = httpx.AsyncClient
    transport = httpx.MockTransport(failing_handler)

    def _tracked_async_client(*args, **kwargs):
        kwargs["transport"] = transport
        hc = real_async_client_cls(*args, **kwargs)
        created_clients.append(hc)
        return hc

    monkeypatch.setattr(analysis_service.httpx, "AsyncClient", _tracked_async_client)

    with pytest.raises(LLMTimeoutError):
        asyncio.run(analysis_service.analyze_project_request("Need a website."))

    assert len(created_clients) == 1
    assert created_clients[0].is_closed is True


def test_injected_llm_client_and_its_http_client_not_closed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": json.dumps(
                        {
                            "domain": "Software & Technology",
                            "project_type": "Mobile App",
                            "confidence": 0.96,
                            "rationale": "Mobile app.",
                        }
                    ),
                }
            },
        )

    async def run() -> tuple[AnalysisResult, bool]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as caller_http:
            injected_llm = LLMClient(http_client=caller_http)
            res = await analysis_service.analyze_project_request(
                "Build an iOS mobile app.",
                llm_client=injected_llm,
            )
            return res, caller_http.is_closed

    result, closed_early = asyncio.run(run())
    assert result.project_type == "Mobile App"
    assert closed_early is False


def test_tag_source_evidence_isolates_foreign_sources_dedupes_and_verifies_offsets() -> None:
    orig_text = "Build an e-commerce website with blog."
    ans1_text = "Target launch in 6 weeks."

    foreign_ev = Evidence(
        source="client_answer",
        source_id="ans_1",
        quote="in 6 weeks",
        quote_start=14,
        quote_end=24,
    )
    existing_orig_ev = Evidence(
        source="original_request",
        source_id="original_request",
        quote="e-commerce website",
        quote_start=9,
        quote_end=27,
    )

    findings = [
        # Already tagged correctly + duplicate -> must not duplicate or relabel foreign evidence
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            evidence=[existing_orig_ev, existing_orig_ev, foreign_ev],
            quote="e-commerce website",
            quote_start=9,
            quote_end=27,
            reason="Confirmed.",
            priority="Blocker",
            applicability="Applicable",
        ),
        # Untagged with unique quote -> offsets recovered & tagged cleanly
        Finding(
            parameter_id="features",
            label="Features",
            status="Confirmed",
            quote="blog",
            reason="Blog requested.",
            priority="Blocker",
            applicability="Applicable",
        ),
        # Missing with fabricated quote -> stripped cleanly
        Finding(
            parameter_id="budget",
            label="Budget",
            status="Missing",
            quote="imagined quote",
            quote_start=0,
            quote_end=14,
            reason="Missing.",
            priority="Blocker",
            applicability="Applicable",
        ),
        # Ambiguous repeated phrase without hint -> not guessed
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Unclear",
            quote="clean",
            reason="Repeated without hint.",
            priority="Important",
            applicability="Applicable",
        ),
    ]

    tagged = analysis_service._tag_source_evidence(
        findings,
        source_type="original_request",
        source_id="original_request",
        source_text=orig_text + " Make it clean and clean.",
    )

    wt, feat, bg, dd = tagged
    assert len(wt.evidence) == 2
    assert wt.evidence[0].source == "original_request"
    assert wt.evidence[1] == foreign_ev  # Foreign evidence preserved, not relabeled!

    assert len(feat.evidence) == 1
    assert feat.evidence[0].source == "original_request"
    assert feat.evidence[0].source_id == "original_request"
    assert (feat.quote_start, feat.quote_end) == (33, 37)

    assert bg.evidence == []
    assert bg.quote is None
    assert bg.quote_start is None
    assert bg.quote_end is None

    assert dd.evidence == []
    assert dd.quote is None

    # Confirm ans_1 text checked against wrong source text drops bogus evidence safely
    wrong_source_tagged = analysis_service._tag_source_evidence(
        [
            Finding(
                parameter_id="timeline",
                label="Timeline",
                status="Confirmed",
                evidence=[foreign_ev],
                quote="in 6 weeks",
                quote_start=14,
                quote_end=24,
                reason="Timeline.",
                priority="Blocker",
                applicability="Applicable",
            )
        ],
        source_type="client_answer",
        source_id="ans_1",
        source_text="Completely different text.",
    )
    assert wrong_source_tagged[0].evidence == []
    assert ans1_text[14:24] == "in 6 weeks"


def test_multiple_client_answers_isolated_and_previous_findings_scoped(monkeypatch) -> None:
    label_calls: list[dict] = []

    async def fake_classify(text, client):
        return (
            ClassificationOutput(
                domain="Software & Technology",
                project_type="Website",
                confidence=0.95,
            ),
            [],
        )

    async def fake_extract(text, specs, client, *, source="original_request", source_id="original_request"):
        if source == "original_request":
            return (
                [
                    ExtractedStatement(
                        parameter_id="website_type",
                        quote="company website",
                        quote_start=7,
                        quote_end=22,
                        source=source,
                        source_id=source_id,
                    )
                ],
                [],
            )
        return (
            [
                ExtractedStatement(
                    parameter_id=specs[0].id,
                    quote=text,
                    quote_start=0,
                    quote_end=len(text),
                    source=source,
                    source_id=source_id,
                )
            ],
            [],
        )

    async def fake_label(
        text,
        statements,
        specs,
        client,
        *,
        source="original_request",
        source_id="original_request",
        previous_findings=None,
    ):
        label_calls.append(
            {
                "source": source,
                "source_id": source_id,
                "prev_param_ids": [f.parameter_id for f in (previous_findings or [])],
            }
        )
        if source == "original_request":
            return (
                [
                    Finding(
                        parameter_id="website_type",
                        label="Website Type",
                        status="Confirmed",
                        quote="company website",
                        quote_start=7,
                        quote_end=22,
                        reason="Confirmed.",
                        priority="Blocker",
                        applicability="Applicable",
                    )
                ],
                [],
            )
        return (
            [
                Finding(
                    parameter_id=specs[0].id,
                    label=specs[0].label,
                    status="Confirmed",
                    quote=text,
                    quote_start=0,
                    quote_end=len(text),
                    reason=f"Clarified in {source_id}.",
                    priority=specs[0].default_priority,
                    applicability="Applicable",
                )
            ],
            [],
        )

    async def fake_questions(findings, specs, client):
        return [], []

    monkeypatch.setattr(analysis_service, "classify_request", fake_classify)
    monkeypatch.setattr(analysis_service, "extract_statements", fake_extract)
    monkeypatch.setattr(analysis_service, "label_statuses", fake_label)
    monkeypatch.setattr(analysis_service, "generate_questions", fake_questions)

    prev_findings = [
        Finding(
            finding_id="finding:timeline",
            parameter_id="timeline",
            label="Timeline",
            status="Missing",
            reason="Missing previously.",
            priority="Blocker",
            applicability="Applicable",
            resolution=ResolutionMetadata(
                state="unresolved",
                history=[
                    ResolutionEvent(
                        previous_status="Unclear",
                        new_status="Missing",
                        source="validator",
                        source_id="validator",
                        evidence_index=None,
                        explanation="Missing.",
                    )
                ],
            ),
        ),
        Finding(
            finding_id="conflict:no_login_vs_auth_required",
            parameter_id="user_authentication",
            label="User Authentication",
            status="Conflict",
            reason="Conflict.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    result = asyncio.run(
        analysis_service.analyze_project_request(
            text="Need a company website.",
            client_answers=[
                ClientAnswer(answer_id="ans_tl", parameter_id="timeline", text="Launch in 6 weeks"),
                ClientAnswer(answer_id="ans_bg", parameter_id="budget", text="$4,000 fixed budget"),
            ],
            previous_findings=prev_findings,
        )
    )

    # Verify per-answer scoping passed only relevant previous_findings
    tl_call = next(c for c in label_calls if c["source_id"] == "ans_tl")
    bg_call = next(c for c in label_calls if c["source_id"] == "ans_bg")
    assert tl_call["prev_param_ids"] == ["timeline"]
    assert bg_call["prev_param_ids"] == []

    by_param = {f.parameter_id: f for f in result.findings}
    tl = by_param["timeline"]
    bg = by_param["budget"]
    assert tl.finding_id == "finding:timeline"
    assert tl.evidence == [
        Evidence(
            source="client_answer",
            source_id="ans_tl",
            quote="Launch in 6 weeks",
            quote_start=0,
            quote_end=17,
        )
    ]
    assert tl.resolution is not None
    assert tl.resolution.state == "resolved"
    assert len(tl.resolution.history) == 2

    assert bg.evidence == [
        Evidence(
            source="client_answer",
            source_id="ans_bg",
            quote="$4,000 fixed budget",
            quote_start=0,
            quote_end=19,
        )
    ]


def test_unresolved_conflict_remains_unresolved_if_llm_omits_conflict_context(monkeypatch) -> None:
    class _OmissiveLLM:
        async def generate_json(self, prompt: str, schema, system_prompt: str = ""):
            if schema is ClassificationOutput:
                return ClassificationOutput(
                    domain="Software & Technology",
                    project_type="Website",
                    confidence=0.94,
                )
            if schema is ExtractionOutput:
                return ExtractionOutput(
                    statements=[
                        ExtractedStatement(
                            parameter_id="website_type",
                            quote="company website",
                            summary="Website.",
                        )
                    ]
                )
            if schema is StatusLabelerOutput:
                return StatusLabelerOutput(
                    findings=[
                        LabeledFindingDraft(
                            statement_id="stmt_1",
                            status="Confirmed",
                            reason="Confirmed.",
                        )
                    ]
                )
            if schema is QuestionGeneratorOutput:
                return QuestionGeneratorOutput(
                    questions=[
                        Question(
                            parameter_id="user_authentication",
                            text="Do you want no login or user accounts?",
                            priority="Blocker",
                        )
                    ]
                )
            raise AssertionError(f"Unexpected schema {schema}")

    req = "Build a company website with no login, and user accounts for members."
    result = asyncio.run(
        analysis_service.analyze_project_request(
            text=req,
            previous_findings=[
                Finding(
                    finding_id="conflict:no_login_vs_auth_required",
                    parameter_id="user_authentication",
                    label="User Authentication",
                    status="Conflict",
                    evidence=[
                        Evidence(
                            source="original_request",
                            source_id="original_request",
                            quote="no login",
                            quote_start=req.index("no login"),
                            quote_end=req.index("no login") + len("no login"),
                        )
                    ],
                    reason="Conflict.",
                    priority="Blocker",
                    applicability="Applicable",
                )
            ],
            llm_client=_OmissiveLLM(),
        )
    )

    auth_conflict = next(
        f for f in result.findings if f.finding_id == "conflict:no_login_vs_auth_required"
    )
    assert auth_conflict.status == "Conflict"
    assert result.brief.user_authentication == TO_BE_CONFIRMED


def test_blank_request_raises_value_error() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        asyncio.run(analysis_service.analyze_project_request("   \n "))
    with pytest.raises(ValueError, match="must not be empty"):
        asyncio.run(analysis_service.analyze_project_request(""))


def test_direct_service_enforces_configured_input_limits_and_raw_lengths() -> None:
    class _UnsupportedShortCircuitLLM:
        async def generate_json(self, prompt: str, schema, system_prompt: str = ""):
            if schema is ClassificationOutput:
                return ClassificationOutput(
                    domain="Software & Technology",
                    project_type="Mobile App",
                    confidence=0.95,
                )
            raise AssertionError(f"Unexpected schema {schema}")

    # 1. Overlong original request text (counting raw trailing whitespace before trimming)
    overlong_padded = "Build a website." + (" " * (settings.max_input_chars - len("Build a website.") + 1))
    assert len(overlong_padded) == settings.max_input_chars + 1
    with pytest.raises(ValueError, match=str(settings.max_input_chars)):
        asyncio.run(
            analysis_service.analyze_project_request(
                overlong_padded,
                llm_client=_UnsupportedShortCircuitLLM(),
            )
        )

    # 2. Too many client answers (> settings.max_client_answers)
    too_many_answers = [
        ClientAnswer(answer_id=f"ans_{i}", parameter_id="timeline", text="June")
        for i in range(settings.max_client_answers + 1)
    ]
    with pytest.raises(ValueError, match=str(settings.max_client_answers)):
        asyncio.run(
            analysis_service.analyze_project_request(
                "Need a website.",
                client_answers=too_many_answers,
                llm_client=_UnsupportedShortCircuitLLM(),
            )
        )

    # 3. Overlong individual client answer constructed via model_construct (raw chars > max_client_answer_chars)
    overlong_ans = ClientAnswer.model_construct(
        answer_id="ans_long",
        parameter_id="timeline",
        text="x" + (" " * settings.max_client_answer_chars),
    )
    with pytest.raises(ValueError, match=str(settings.max_client_answer_chars)):
        asyncio.run(
            analysis_service.analyze_project_request(
                "Need a website.",
                client_answers=[overlong_ans],
                llm_client=_UnsupportedShortCircuitLLM(),
            )
        )

    # 4. Excessive total answer chars (> settings.max_total_client_answer_chars) counted raw before trimming
    per_answer_len = settings.max_client_answer_chars
    num_full = settings.max_total_client_answer_chars // per_answer_len
    padded_answers = [
        ClientAnswer.model_construct(
            answer_id=f"ans_tot_{i}",
            parameter_id="features",
            text=("x" * (per_answer_len - 1)) + " ",
        )
        for i in range(num_full)
    ] + [
        ClientAnswer.model_construct(
            answer_id="ans_tot_extra",
            parameter_id="features",
            text="y",
        )
    ]
    assert sum(len(a.text) for a in padded_answers) == settings.max_total_client_answer_chars + 1
    with pytest.raises(ValueError, match=str(settings.max_total_client_answer_chars)):
        asyncio.run(
            analysis_service.analyze_project_request(
                "Need a website.",
                client_answers=padded_answers,
                llm_client=_UnsupportedShortCircuitLLM(),
            )
        )

    # 5. Valid boundary values succeed
    exact_max_text = "x" * settings.max_input_chars
    exact_max_answers = [
        ClientAnswer(
            answer_id=f"ans_ok_{i}",
            parameter_id="features",
            text="y" * per_answer_len,
        )
        for i in range(num_full)
    ]
    res = asyncio.run(
        analysis_service.analyze_project_request(
            exact_max_text,
            client_answers=exact_max_answers,
            llm_client=_UnsupportedShortCircuitLLM(),
        )
    )
    assert res.project_type == "Mobile App"


def test_client_answer_extraction_gap_fallback_and_conflict_resolution(monkeypatch) -> None:
    """When Stage 3 extracts nothing for a client_answer, deterministic fallback preserves exact evidence safely."""

    async def fake_classify(text, client):
        return (
            ClassificationOutput(
                domain="Software & Technology",
                project_type="Website",
                confidence=0.9,
            ),
            [],
        )

    async def fake_extract(text, specs, client, *, source="original_request", source_id="original_request"):
        # Simulate Qwen3 extracting nothing for client_answer
        return [], []

    async def fake_label(
        text,
        statements,
        specs,
        client,
        *,
        source="original_request",
        source_id="original_request",
        previous_findings=None,
    ):
        return [], []

    async def fake_questions(findings, specs, client):
        return [], []

    monkeypatch.setattr(analysis_service, "classify_request", fake_classify)
    monkeypatch.setattr(analysis_service, "extract_statements", fake_extract)
    monkeypatch.setattr(analysis_service, "label_statuses", fake_label)
    monkeypatch.setattr(analysis_service, "generate_questions", fake_questions)

    bakery_text = (
        "Hi! We need a modern e-commerce website for our local bakery with online payments "
        "and a daily pastry menu. Maybe let customers log in for loyalty points, but keep it "
        "a simple static site if possible. Looking to launch next month."
    )
    pass1 = asyncio.run(analysis_service.analyze_project_request(text=bakery_text))
    wt1 = next(f for f in pass1.findings if f.parameter_id == "website_type")
    assert wt1.status == "Unclear"
    assert any(ev.quote for ev in wt1.evidence)

    # 1. Bakery answer prioritizing online payments with "simple" modifier updates website_type -> Unclear
    bakery_ans_text = (
        "Prioritize online payments and ordering functionality. Customer login and loyalty points "
        "are optional and should be excluded from the initial version. The website should remain "
        "as simple as possible while supporting online payments."
    )
    pass2_bakery = asyncio.run(
        analysis_service.analyze_project_request(
            text=bakery_text,
            client_answers=[
                ClientAnswer(
                    answer_id="ans_website_type_1",
                    parameter_id="website_type",
                    text=bakery_ans_text,
                )
            ],
            previous_findings=pass1.findings,
        )
    )
    assert all(f.status != "Conflict" for f in pass2_bakery.findings)
    wt = next(f for f in pass2_bakery.findings if f.parameter_id == "website_type")
    assert wt.status == "Unclear"
    assert wt.vague_term == "simple"
    ans_ev = next(ev for ev in wt.evidence if ev.source == "client_answer")
    assert ans_ev.source_id == "ans_website_type_1"
    assert ans_ev.quote == bakery_ans_text
    assert (ans_ev.quote_start, ans_ev.quote_end) == (0, len(bakery_ans_text))
    assert any(ev.source == "original_request" for ev in wt.evidence)
    assert wt.resolution is not None and wt.resolution.state == "unresolved"

    # 2. Ambiguous answer keeps website_type Unclear and preserves exact trimmed offsets
    ambig_raw = "  Make it a simple site and decide later.  "
    ambig_ans = ClientAnswer(
        answer_id="ans_wt_ambig",
        parameter_id="website_type",
        text=ambig_raw,
    )
    pass2_ambig = asyncio.run(
        analysis_service.analyze_project_request(
            text=bakery_text,
            client_answers=[ambig_ans],
            previous_findings=pass1.findings,
        )
    )
    wt_ambig = next(f for f in pass2_ambig.findings if f.parameter_id == "website_type")
    assert wt_ambig.status == "Unclear"
    ambig_ev = next(ev for ev in wt_ambig.evidence if ev.source == "client_answer")
    assert ambig_ev.source_id == "ans_wt_ambig"
    assert ambig_ev.quote == ambig_raw.strip()
    assert ambig_ans.text[ambig_ev.quote_start:ambig_ev.quote_end] == ambig_raw.strip()

    # 3. Explicit static-site choice rejecting online payments stays Unclear without auto-Confirming when fallback is used
    static_ans = "Keep it a static site only, no online payments or user login."
    pass2_static = asyncio.run(
        analysis_service.analyze_project_request(
            text=bakery_text,
            client_answers=[
                ClientAnswer(
                    answer_id="ans_wt_static",
                    parameter_id="website_type",
                    text=static_ans,
                )
            ],
            previous_findings=pass1.findings,
        )
    )
    assert all(f.status != "Conflict" for f in pass2_static.findings)
    wt_static = next(f for f in pass2_static.findings if f.parameter_id == "website_type")
    assert wt_static.status == "Unclear"
    assert any(ev.source == "client_answer" and ev.source_id == "ans_wt_static" for ev in wt_static.evidence)

    # 4. Answer restating both sides keeps website_type Unclear
    pass2_both = asyncio.run(
        analysis_service.analyze_project_request(
            text=bakery_text,
            client_answers=[
                ClientAnswer(
                    answer_id="ans_wt_both",
                    parameter_id="website_type",
                    text="Keep it a static site and also support online payments.",
                )
            ],
            previous_findings=pass1.findings,
        )
    )
    wt_both = next(f for f in pass2_both.findings if f.parameter_id == "website_type")
    assert wt_both.status == "Unclear"

    # 5. Retracted/superseded answer omitted from client_answers cannot re-enter via previous_findings
    pass3_retracted = asyncio.run(
        analysis_service.analyze_project_request(
            text=bakery_text,
            client_answers=[],
            previous_findings=pass2_bakery.findings,
        )
    )
    wt_retracted = next(
        f for f in pass3_retracted.findings if f.parameter_id == "website_type"
    )
    assert wt_retracted.status == "Unclear"
    assert all(ev.source_id != "ans_website_type_1" for ev in wt_retracted.evidence)
    assert any("ans_website_type_1" in w for w in pass3_retracted.warnings)

    # 6. Blank/invalid answer_id is rejected by AnalyzeRequest validation
    with pytest.raises(ValueError):
        ClientAnswer(answer_id="   ", parameter_id="website_type", text="Static site")


