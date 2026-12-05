"""Versioned JSON knowledge base loader utilities."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_KB_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=8)
def load_kb_file(filename: str) -> dict[str, Any]:
    """Load and cache a JSON knowledge base file from backend/app/knowledge_base/."""
    path = _KB_DIR / filename
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)
