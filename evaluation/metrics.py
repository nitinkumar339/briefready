"""Evaluation metrics calculator for BriefReady.

Computes:
- Extraction precision & recall (Confirmed parameters)
- Gap precision & recall (Unclear / Missing / Conflict parameters)
- Evidence accuracy (percentage of Confirmed/Unclear findings with valid substring quotes)
- Unsupported-confirmation count (Confirmed findings without valid quotes)

Reports `real_anonymised` and `team_written` groups separately.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.pipeline.validator import find_quote_offsets
from app.schemas.analysis import AnalysisResult


@dataclass
class GroupMetrics:
    group: str
    count: int
    extraction_precision: float
    extraction_recall: float
    gap_precision: float
    gap_recall: float
    evidence_accuracy: float
    unsupported_confirmations: int


def _safe_div(num: float, den: float) -> float:
    return round(num / den, 4) if den > 0 else 0.0


def evaluate_predictions(
    samples: list[dict[str, Any]],
    labels: list[dict[str, Any]],
    predictions: dict[str, AnalysisResult],
) -> dict[str, GroupMetrics]:
    """Compute metrics grouped separately by `source` (`real_anonymised` vs `team_written`)."""
    label_map = {item["id"]: item for item in labels}
    by_source: dict[str, list[dict[str, Any]]] = {"real_anonymised": [], "team_written": []}
    for sample in samples:
        src = sample.get("source", "team_written")
        if src in by_source and sample["id"] in label_map and sample["id"] in predictions:
            by_source[src].append(sample)

    results: dict[str, GroupMetrics] = {}
    for source, group_samples in by_source.items():
        ext_tp = ext_fp = ext_fn = 0
        gap_tp = gap_fp = gap_fn = 0
        total_quoted = 0
        valid_quoted = 0
        unsupported_confirmed = 0

        for sample in group_samples:
            sid = sample["id"]
            text = sample["text"]
            gold = label_map[sid]
            pred = predictions[sid]

            pred_confirmed = {f.parameter_id for f in pred.findings if f.status == "Confirmed"}
            gold_confirmed = set(gold.get("expected_confirmed_params", []))
            ext_tp += len(pred_confirmed & gold_confirmed)
            ext_fp += len(pred_confirmed - gold_confirmed)
            ext_fn += len(gold_confirmed - pred_confirmed)

            pred_gaps = {
                f.parameter_id
                for f in pred.findings
                if f.status in ("Unclear", "Missing", "Conflict")
            }
            gold_gaps = set(gold.get("expected_gap_params", []))
            gap_tp += len(pred_gaps & gold_gaps)
            gap_fp += len(pred_gaps - gold_gaps)
            gap_fn += len(gold_gaps - pred_gaps)

            for f in pred.findings:
                if f.status in ("Confirmed", "Unclear"):
                    total_quoted += 1
                    orig_evidence = [ev for ev in f.evidence if ev.source == "original_request"]
                    if orig_evidence:
                        is_valid = all(
                            0 <= ev.quote_start < ev.quote_end <= len(text)
                            and text[ev.quote_start : ev.quote_end].lower() == ev.quote.lower()
                            for ev in orig_evidence
                        )
                    elif f.evidence:
                        is_valid = True
                    else:
                        is_valid = find_quote_offsets(f.quote, text) is not None
                    if is_valid:
                        valid_quoted += 1
                    elif f.status == "Confirmed":
                        unsupported_confirmed += 1

        results[source] = GroupMetrics(
            group=source,
            count=len(group_samples),
            extraction_precision=_safe_div(ext_tp, ext_tp + ext_fp),
            extraction_recall=_safe_div(ext_tp, ext_tp + ext_fn),
            gap_precision=_safe_div(gap_tp, gap_tp + gap_fp),
            gap_recall=_safe_div(gap_tp, gap_tp + gap_fn),
            evidence_accuracy=_safe_div(valid_quoted, total_quoted),
            unsupported_confirmations=unsupported_confirmed,
        )

    return results


if __name__ == "__main__":
    eval_dir = Path(__file__).resolve().parent
    samples_data = json.loads((eval_dir / "sample_requests.json").read_text(encoding="utf-8"))
    labels_data = json.loads((eval_dir / "labelled_outputs.json").read_text(encoding="utf-8"))
    print(
        f"Loaded {len(samples_data)} sample requests and {len(labels_data)} labelled references. "
        "Pass live/mocked AnalysisResult predictions into evaluate_predictions() to compute metrics."
    )
