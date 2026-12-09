"""Unit tests for provider-neutral LLMClient using mocked httpx transports."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from pydantic import BaseModel

from app.services.llm_client import (
    LLMClient,
    LLMInvalidResponseError,
    LLMModelNotFoundError,
    LLMTimeoutError,
    LLMUnavailableError,
)


class _SampleSchema(BaseModel):
    project_type: str
    confidence: float


def test_llm_client_ollama_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "qwen3:8b"
        assert body["stream"] is False
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": json.dumps({"project_type": "Website", "confidence": 0.91}),
                }
            },
        )

    async def run() -> _SampleSchema:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = LLMClient(
                provider="ollama",
                base_url="http://localhost:11434",
                model="qwen3:8b",
                timeout=30.0,
                temperature=0.1,
                http_client=http_client,
            )
            return await client.generate_json("Classify this", _SampleSchema)

    result = asyncio.run(run())
    assert result.project_type == "Website"
    assert result.confidence == 0.91


def test_llm_client_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = LLMClient(http_client=http_client)
            await client.generate_json("Classify", _SampleSchema)

    with pytest.raises(LLMUnavailableError):
        asyncio.run(run())


def test_llm_client_model_not_installed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model 'qwen3:8b' not found"})

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = LLMClient(http_client=http_client)
            await client.generate_json("Classify", _SampleSchema)

    with pytest.raises(LLMModelNotFoundError):
        asyncio.run(run())


def test_llm_client_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = LLMClient(http_client=http_client)
            await client.generate_json("Classify", _SampleSchema)

    with pytest.raises(LLMTimeoutError):
        asyncio.run(run())


def test_llm_client_invalid_json_and_schema_mismatch() -> None:
    def invalid_json_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "{bad json"}},
        )

    def bad_schema_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps({"wrong": 123})}},
        )

    async def run_bad_json() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(invalid_json_handler)) as hc:
            client = LLMClient(http_client=hc)
            await client.generate_json("Classify", _SampleSchema)

    async def run_bad_schema() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(bad_schema_handler)) as hc:
            client = LLMClient(http_client=hc)
            await client.generate_json("Classify", _SampleSchema)

    with pytest.raises(LLMInvalidResponseError):
        asyncio.run(run_bad_json())
    with pytest.raises(LLMInvalidResponseError):
        asyncio.run(run_bad_schema())


def test_llm_client_strips_complete_think_block() -> None:
    content = (
        '<think>Consider example {"project_type": "Mobile App", "confidence": 0.2}\n'
        "Actually this is a website.</think>\n"
        '{"project_type": "Website", "confidence": 0.94}'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": content}},
        )

    async def run() -> _SampleSchema:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as hc:
            client = LLMClient(http_client=hc)
            return await client.generate_json("Classify", _SampleSchema)

    result = asyncio.run(run())
    assert result.project_type == "Website"
    assert result.confidence == 0.94


def test_llm_client_handles_incomplete_think_blocks_safely() -> None:
    def unclosed_no_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "<think>still reasoning..."}},
        )

    def unclosed_with_json_inside_think(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": '<think>drafting {"project_type": "Website", "confidence": 0.9}',
                }
            },
        )

    def orphaned_closing_tag(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": 'unfinished reasoning prefix</think>\n{"project_type": "Website", "confidence": 0.88}',
                }
            },
        )

    async def call_with(handler) -> _SampleSchema:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as hc:
            client = LLMClient(http_client=hc)
            return await client.generate_json("Classify", _SampleSchema)

    with pytest.raises(LLMInvalidResponseError):
        asyncio.run(call_with(unclosed_no_json))
    with pytest.raises(LLMInvalidResponseError):
        asyncio.run(call_with(unclosed_with_json_inside_think))

    recovered = asyncio.run(call_with(orphaned_closing_tag))
    assert recovered.project_type == "Website"
    assert recovered.confidence == 0.88


def test_llm_client_extracts_json_from_harmless_prose_and_fences() -> None:
    prose_content = (
        "Here is the structured JSON output:\n"
        "```json\n"
        '{"project_type": "Website", "confidence": 0.87}\n'
        "```\n"
        "Let me know if anything else is needed."
    )
    plain_prose = 'Analysis result: {"project_type": "Website", "confidence": 0.85} -- done.'

    def make_handler(text: str):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": text}},
            )

        return handler

    async def run(text: str) -> _SampleSchema:
        async with httpx.AsyncClient(transport=httpx.MockTransport(make_handler(text))) as hc:
            client = LLMClient(http_client=hc)
            return await client.generate_json("Classify", _SampleSchema)

    res_fenced = asyncio.run(run(prose_content))
    assert res_fenced.project_type == "Website"
    assert res_fenced.confidence == 0.87

    res_plain = asyncio.run(run(plain_prose))
    assert res_plain.project_type == "Website"
    assert res_plain.confidence == 0.85


def test_llm_client_rejects_truncated_and_malformed_json() -> None:
    bad_payloads = [
        "",
        "   \n  ",
        '{"project_type": "Website", "confidence": ',
        '{"outer": {"project_type": "Website", "confidence": 0.9}',
        '{"project_type": "Website", "confidence": 0.9}, {"extra": 1}',
        "[1, 2, 3]",
    ]

    for payload_text in bad_payloads:
        def handler(request: httpx.Request, text: str = payload_text) -> httpx.Response:
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": text}},
            )

        async def run(h=handler) -> None:
            async with httpx.AsyncClient(transport=httpx.MockTransport(h)) as hc:
                client = LLMClient(http_client=hc)
                await client.generate_json("Classify", _SampleSchema)

        with pytest.raises(LLMInvalidResponseError):
            asyncio.run(run())


def test_llm_client_thinking_option_and_legacy_ollama_fallback(monkeypatch) -> None:
    from app.services import llm_client as llm_module

    seen_bodies: list[dict] = []

    def default_handler(request: httpx.Request) -> httpx.Response:
        seen_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": '{"project_type": "Website", "confidence": 0.9}'}},
        )

    async def run_default() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(default_handler)) as hc:
            client = LLMClient(http_client=hc)
            await client.generate_json("Classify", _SampleSchema)

    asyncio.run(run_default())
    assert seen_bodies[0]["think"] is False

    # Configurable via settings / constructor
    seen_bodies.clear()
    monkeypatch.setattr(llm_module.settings, "llm_think", True)

    async def run_enabled() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(default_handler)) as hc:
            client = LLMClient(http_client=hc)
            await client.generate_json("Classify", _SampleSchema)

    asyncio.run(run_enabled())
    assert seen_bodies[0]["think"] is True

    # Graceful fallback when Ollama rejects `think` field
    fallback_bodies: list[dict] = []

    def legacy_ollama_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        fallback_bodies.append(body)
        if "think" in body:
            return httpx.Response(400, json={"error": "unknown field 'think'"})
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": '{"project_type": "Website", "confidence": 0.92}'}},
        )

    async def run_legacy() -> list[_SampleSchema]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(legacy_ollama_handler)) as hc:
            client = LLMClient(http_client=hc, think=False)
            first = await client.generate_json("Classify 1", _SampleSchema)
            second = await client.generate_json("Classify 2", _SampleSchema)
            return [first, second]

    results = asyncio.run(run_legacy())
    assert len(results) == 2
    assert results[0].confidence == 0.92
    assert results[1].confidence == 0.92
    # Call 1 had think -> 400 -> retry without think; Call 2 omitted think directly
    assert len(fallback_bodies) == 3
    assert "think" in fallback_bodies[0]
    assert "think" not in fallback_bodies[1]
    assert "think" not in fallback_bodies[2]


def test_llm_client_reuses_injected_http_client_without_closing() -> None:
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": json.dumps({"project_type": "Website", "confidence": 0.9 + call_count * 0.01}),
                }
            },
        )

    async def run() -> tuple[list[_SampleSchema], bool]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as shared_client:
            client = LLMClient(http_client=shared_client)
            r1 = await client.generate_json("Prompt 1", _SampleSchema)
            still_open_mid = not shared_client.is_closed
            r2 = await client.generate_json("Prompt 2", _SampleSchema)
            still_open_end = not shared_client.is_closed
            assert still_open_mid and still_open_end
            return [r1, r2], shared_client.is_closed

    outputs, closed_before_exit = asyncio.run(run())
    assert call_count == 2
    assert closed_before_exit is False
    assert outputs[0].confidence == pytest.approx(0.91)
    assert outputs[1].confidence == pytest.approx(0.92)


class _NestedItem(BaseModel):
    label: str
    note: str | None = None


class _NestedSchema(BaseModel):
    items: list[_NestedItem]


def test_llm_client_gemini_success_and_schema_sanitization() -> None:
    captured_body: dict = {}
    captured_headers: dict[str, str] = {}
    captured_url: str = ""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_body, captured_headers, captured_url
        captured_url = str(request.url)
        captured_headers = dict(request.headers)
        captured_body = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"thought": True, "text": "internal thought"},
                                {
                                    "text": json.dumps(
                                        {"items": [{"label": "website_type", "note": "ecommerce"}]}
                                    )
                                },
                            ]
                        }
                    }
                ]
            },
        )

    async def run() -> _NestedSchema:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = LLMClient(
                provider="gemini",
                model="gemini-3.8-flash",
                api_key="test-gemini-secret-key",
                temperature=0.0,
                http_client=http_client,
                max_retries=1,
                retry_backoff_seconds=0.0,
            )
            return await client.generate_json("Extract items", _NestedSchema)

    result = asyncio.run(run())
    assert len(result.items) == 1
    assert result.items[0].label == "website_type"
    assert result.items[0].note == "ecommerce"

    assert captured_url == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
    assert "test-gemini-secret-key" not in captured_url
    assert captured_headers.get("x-goog-api-key") == "test-gemini-secret-key"

    gen_cfg = captured_body["generationConfig"]
    assert gen_cfg["responseMimeType"] == "application/json"
    schema_str = json.dumps(gen_cfg["responseJsonSchema"])
    assert "$defs" not in schema_str
    assert "$ref" not in schema_str
    assert "additionalProperties" not in schema_str


def test_llm_client_gemini_missing_api_key_raises_unavailable() -> None:
    async def run() -> None:
        client = LLMClient(
            provider="gemini",
            model="gemini-3.8-flash",
            api_key="",
        )
        await client.generate_json("Classify", _SampleSchema)

    with pytest.raises(LLMUnavailableError, match="GEMINI_API_KEY"):
        asyncio.run(run())


def test_llm_client_gemini_rate_limit_retries_and_exhaustion() -> None:
    from app.services.llm_client import LLMRateLimitError

    attempts = 0

    def retry_then_ok(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={"error": {"message": "rate limit"}})
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps({"project_type": "Website", "confidence": 0.95})}]}}
                ]
            },
        )

    async def run_ok() -> _SampleSchema:
        async with httpx.AsyncClient(transport=httpx.MockTransport(retry_then_ok)) as hc:
            client = LLMClient(
                provider="gemini",
                model="gemini-3.8-flash",
                api_key="k",
                http_client=hc,
                max_retries=2,
                retry_backoff_seconds=0.0,
            )
            return await client.generate_json("Classify", _SampleSchema)

    res = asyncio.run(run_ok())
    assert attempts == 2
    assert res.project_type == "Website"

    def always_429(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "quota exceeded"}})

    async def run_exhaust() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(always_429)) as hc:
            client = LLMClient(
                provider="gemini",
                model="gemini-3.8-flash",
                api_key="k",
                http_client=hc,
                max_retries=1,
                retry_backoff_seconds=0.0,
            )
            await client.generate_json("Classify", _SampleSchema)

    with pytest.raises(LLMRateLimitError):
        asyncio.run(run_exhaust())


def test_llm_client_gemini_error_and_malformed_responses() -> None:
    def auth_err(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"message": "API key invalid"}})

    def not_found(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"message": "model not found"}})

    def blocked_empty(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"candidates": [], "promptFeedback": {"blockReason": "SAFETY"}})

    def bad_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{not json"}]}}]})

    def bad_schema(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"wrong": 1}'}]}}]})

    def timeout_err(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    async def invoke(handler) -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as hc:
            client = LLMClient(
                provider="gemini",
                model="gemini-3.8-flash",
                api_key="k",
                http_client=hc,
                max_retries=0,
                retry_backoff_seconds=0.0,
            )
            await client.generate_json("Classify", _SampleSchema)

    with pytest.raises(LLMUnavailableError):
        asyncio.run(invoke(auth_err))
    with pytest.raises(LLMModelNotFoundError):
        asyncio.run(invoke(not_found))
    with pytest.raises(LLMInvalidResponseError):
        asyncio.run(invoke(blocked_empty))
    with pytest.raises(LLMInvalidResponseError):
        asyncio.run(invoke(bad_json))
    with pytest.raises(LLMInvalidResponseError):
        asyncio.run(invoke(bad_schema))
    with pytest.raises(LLMTimeoutError):
        asyncio.run(invoke(timeout_err))
