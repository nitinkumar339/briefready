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
