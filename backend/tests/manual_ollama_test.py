"""Manual integration test against a real local Ollama instance running qwen3:8b.

Run from backend/:
    python tests/manual_ollama_test.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.analysis_service import analyze_project_request


async def main() -> None:
    sample_request = (
        "Hi, we need an e-commerce website with online payments for our clothing brand. "
        "We want a modern design and maybe a blog section. Let us know what else you need."
    )
    result = await analyze_project_request(sample_request)
    print(json.dumps(result.model_dump(), indent=2))


if __name__ == "__main__":
    asyncio.run(main())
