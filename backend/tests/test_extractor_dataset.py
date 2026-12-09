"""Automated validation tests for BriefReady Stage 3 Extractor Dataset v2 (Improved)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.knowledge_base import load_kb_file
from app.pipeline.extractor import ExtractionOutput

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = REPO_ROOT / "training" / "extractor_dataset_v2"


def _load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _extract_client_request(user_prompt: str) -> str:
    match = re.search(
        r"<untrusted_client_request>\s*(.*?)\s*</untrusted_client_request>",
        user_prompt,
        re.DOTALL,
    )
    assert match is not None, "User prompt missing <untrusted_client_request> wrapper."
    return match.group(1)


def test_dataset_v2_schema_grounding_null_offsets_and_parameter_ids() -> None:
    kb = load_kb_file("website_parameters.json")
    allowed_params = {p["id"] for p in kb.get("parameters", [])}

    for fname in ("train.jsonl", "validation.jsonl", "test.jsonl", "external_weakly_labelled.jsonl"):
        rows = _load_jsonl(DATASET_DIR / fname)
        assert len(rows) > 0, f"{fname} must not be empty"

        for idx, row in enumerate(rows):
            messages = row["messages"]
            assert [m["role"] for m in messages] == ["system", "user", "assistant"]
            user_prompt = messages[1]["content"]
            assert 'Always set "quote_start": null and "quote_end": null' in user_prompt
            source_text = _extract_client_request(user_prompt)

            parsed = ExtractionOutput.model_validate_json(messages[2]["content"])
            for st in parsed.statements:
                assert st.parameter_id in allowed_params, f"{fname}[{idx}] unknown param {st.parameter_id}"
                assert st.quote in source_text, f"{fname}[{idx}] quote missing from source"
                assert st.quote_start is None and st.quote_end is None, f"{fname}[{idx}] offsets must be null"
                assert st.summary.strip(), f"{fname}[{idx}] empty summary"
                assert st.summary.strip() != st.quote.strip(), f"{fname}[{idx}] summary copied quote verbatim"


def test_dataset_v2_no_split_leakage_or_duplicate_records() -> None:
    seen_ids: dict[str, str] = {}
    seen_texts: dict[str, str] = {}

    for split in ("train.jsonl", "validation.jsonl", "test.jsonl", "external_weakly_labelled.jsonl"):
        rows = _load_jsonl(DATASET_DIR / split)
        for row in rows:
            rid = row["source_record_id"]
            assert rid not in seen_ids, f"Duplicate source_record_id {rid} across {seen_ids[rid]} and {split}"
            seen_ids[rid] = split

            src = _extract_client_request(row["messages"][1]["content"]).strip()
            assert src not in seen_texts, f"Duplicate source text across {seen_texts[src]} and {split}"
            seen_texts[src] = split


def test_dataset_v2_provenance_integrity_and_empty_examples() -> None:
    empty_total = 0
    for split in ("train.jsonl", "validation.jsonl", "test.jsonl"):
        rows = _load_jsonl(DATASET_DIR / split)
        split_empties = 0
        for row in rows:
            assert row["provenance"] == "synthetic"
            assert row["annotation_status"] == "programmatically_verified_synthetic"
            assert row["annotation_status"] != "human_reviewed"
            parsed = ExtractionOutput.model_validate_json(row["messages"][2]["content"])
            if len(parsed.statements) == 0:
                split_empties += 1
        assert split_empties >= 1, f"{split} must include at least one empty-output example"
        empty_total += split_empties
    assert empty_total >= 5

    ext_rows = _load_jsonl(DATASET_DIR / "external_weakly_labelled.jsonl")
    assert len(ext_rows) == 35
    for row in ext_rows:
        assert row["provenance"] == "external_weakly_labelled"
        assert row["annotation_status"] == "proposed_not_human_approved"

    human_rows = _load_jsonl(DATASET_DIR / "human_reviewed.jsonl")
    assert human_rows == []
