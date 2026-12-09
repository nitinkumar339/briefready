"""Evaluate Base Qwen/Qwen3-8B vs. Fine-Tuned LoRA Adapter on Stage 3 Extraction.

Supports both:
1. Live HF + PEFT inference on GPU (--base-model + --adapter-dir)
2. Offline metric evaluation from saved JSONL predictions (--base-preds / --tuned-preds)

Keeps model metrics strictly separated from deterministic backend offset resolver metrics.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.knowledge_base import load_kb_file  # noqa: E402
from app.pipeline.extractor import (  # noqa: E402
    ExtractionOutput,
    _resolve_statement_quote_with_reason,
)

DEFAULT_TEST_FILE = REPO_ROOT / "training" / "extractor_dataset_v2" / "test.jsonl"
CLIENT_START_TAG = "<untrusted_client_request>\n"
CLIENT_END_TAG = "\n</untrusted_client_request>"


def load_allowed_parameters() -> set[str]:
    kb = load_kb_file("website_parameters.json")
    return {p["id"] for p in kb.get("parameters", []) if isinstance(p, dict) and "id" in p}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def extract_client_text(record: dict[str, Any]) -> str:
    user_content = record["messages"][1]["content"]
    s_idx = user_content.index(CLIENT_START_TAG) + len(CLIENT_START_TAG)
    e_idx = user_content.index(CLIENT_END_TAG)
    return user_content[s_idx:e_idx]


def _prf(tp: int, fp: int, fn: int) -> dict[str, float | int]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
    recall = tp / (tp + fn) if (tp + fn) > 0 else (1.0 if fp == 0 else 0.0)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def _tokenize_words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _token_f1(pred: str, gold: str) -> float:
    p_toks = _tokenize_words(pred)
    g_toks = _tokenize_words(gold)
    if not p_toks and not g_toks:
        return 1.0
    if not p_toks or not g_toks:
        return 0.0
    inter = len(p_toks & g_toks)
    if inter == 0:
        return 0.0
    p = inter / len(p_toks)
    r = inter / len(g_toks)
    return 2 * p * r / (p + r)


def evaluate_predictions(
    gold_records: list[dict[str, Any]],
    pred_raw_outputs: dict[str, str],
    allowed_params: set[str],
) -> dict[str, Any]:
    """Compute all model-level and deterministic-offset-resolver metrics."""
    n_examples = len(gold_records)
    json_valid_count = 0
    schema_valid_count = 0

    param_tp = param_fp = param_fn = 0
    per_param_counts: dict[str, Counter[str]] = {
        pid: Counter({"tp": 0, "fp": 0, "fn": 0, "gold": 0, "pred": 0})
        for pid in sorted(allowed_params)
    }

    quote_tp = quote_fp = quote_fn = 0
    total_pred_statements = 0
    total_gold_statements = 0
    verbatim_quote_count = 0
    null_offset_count = 0
    non_verbatim_hallucination_count = 0
    unknown_param_count = 0

    non_empty_summary_count = 0
    non_copy_summary_count = 0
    matched_summary_f1_scores: list[float] = []

    resolver_resolved = 0
    resolver_missing = 0
    resolver_duplicate = 0

    for rec in gold_records:
        rec_id = rec["source_record_id"]
        client_text = extract_client_text(rec)
        gold_obj = ExtractionOutput.model_validate_json(rec["messages"][2]["content"])
        gold_stmts = gold_obj.statements
        total_gold_statements += len(gold_stmts)

        gold_param_set = {s.parameter_id for s in gold_stmts}
        for pid in gold_param_set:
            if pid in per_param_counts:
                per_param_counts[pid]["gold"] += 1

        gold_pairs = Counter((s.parameter_id, s.quote) for s in gold_stmts)
        gold_summary_by_pair: dict[tuple[str, str], str] = {
            (s.parameter_id, s.quote): s.summary for s in gold_stmts
        }

        raw_out = pred_raw_outputs.get(rec_id, "")
        parsed_json: Any = None
        try:
            parsed_json = json.loads(raw_out.strip())
            json_valid_count += 1
        except Exception:
            parsed_json = None

        pred_stmts = []
        if isinstance(parsed_json, dict):
            try:
                validated = ExtractionOutput.model_validate(parsed_json)
                if all(s.parameter_id in allowed_params for s in validated.statements):
                    schema_valid_count += 1
                pred_stmts = validated.statements
            except Exception:
                pred_stmts = []

        total_pred_statements += len(pred_stmts)

        pred_param_set = {s.parameter_id for s in pred_stmts if s.parameter_id in allowed_params}
        unknown_param_count += sum(1 for s in pred_stmts if s.parameter_id not in allowed_params)

        param_tp += len(gold_param_set & pred_param_set)
        param_fp += len(pred_param_set - gold_param_set)
        param_fn += len(gold_param_set - pred_param_set)

        for pid in sorted(allowed_params):
            in_g = pid in gold_param_set
            in_p = pid in pred_param_set
            if in_p:
                per_param_counts[pid]["pred"] += 1
            if in_g and in_p:
                per_param_counts[pid]["tp"] += 1
            elif in_p and not in_g:
                per_param_counts[pid]["fp"] += 1
            elif in_g and not in_p:
                per_param_counts[pid]["fn"] += 1

        pred_pairs = Counter((s.parameter_id, s.quote) for s in pred_stmts)
        matched_pairs = gold_pairs & pred_pairs
        tp_here = sum(matched_pairs.values())
        fp_here = sum((pred_pairs - gold_pairs).values())
        fn_here = sum((gold_pairs - pred_pairs).values())
        quote_tp += tp_here
        quote_fp += fp_here
        quote_fn += fn_here

        for st in pred_stmts:
            if st.quote_start is None and st.quote_end is None:
                null_offset_count += 1

            is_verbatim = bool(st.quote) and (st.quote in client_text)
            if is_verbatim:
                verbatim_quote_count += 1
            else:
                non_verbatim_hallucination_count += 1

            if st.summary.strip():
                non_empty_summary_count += 1
            if st.summary.strip() and st.summary.strip() != st.quote.strip():
                non_copy_summary_count += 1

            pair = (st.parameter_id, st.quote)
            if pair in gold_summary_by_pair:
                matched_summary_f1_scores.append(
                    _token_f1(st.summary, gold_summary_by_pair[pair])
                )

            # Separate deterministic backend offset resolver check
            resolved, reason = _resolve_statement_quote_with_reason(
                client_text, st.quote, st.quote_start, st.quote_end
            )
            if resolved is not None:
                resolver_resolved += 1
            elif reason == "duplicate":
                resolver_duplicate += 1
            else:
                resolver_missing += 1

    per_param_metrics = {
        pid: {
            "gold_records": counts["gold"],
            "pred_records": counts["pred"],
            **_prf(counts["tp"], counts["fp"], counts["fn"]),
        }
        for pid, counts in per_param_counts.items()
    }

    mean_summary_f1 = (
        round(sum(matched_summary_f1_scores) / len(matched_summary_f1_scores), 4)
        if matched_summary_f1_scores
        else 0.0
    )

    return {
        "example_count": n_examples,
        "gold_statement_count": total_gold_statements,
        "pred_statement_count": total_pred_statements,
        "model_metrics": {
            "json_validity_rate": round(json_valid_count / n_examples, 4) if n_examples else 0.0,
            "schema_validity_rate": round(schema_valid_count / n_examples, 4) if n_examples else 0.0,
            "null_offset_compliance_rate": (
                round(null_offset_count / total_pred_statements, 4)
                if total_pred_statements
                else 1.0
            ),
            "unknown_parameter_id_count": unknown_param_count,
            "parameter_id": _prf(param_tp, param_fp, param_fn),
            "exact_quote_accuracy": (
                round(verbatim_quote_count / total_pred_statements, 4)
                if total_pred_statements
                else 0.0
            ),
            "quote_pair_match": _prf(quote_tp, quote_fp, quote_fn),
            "missing_statements_count": quote_fn,
            "hallucinated_statements": {
                "non_verbatim_quotes": non_verbatim_hallucination_count,
                "false_positive_statements": quote_fp,
            },
            "summary_quality": {
                "non_empty_summary_rate": (
                    round(non_empty_summary_count / total_pred_statements, 4)
                    if total_pred_statements
                    else 1.0
                ),
                "non_verbatim_paraphrase_rate": (
                    round(non_copy_summary_count / total_pred_statements, 4)
                    if total_pred_statements
                    else 1.0
                ),
                "matched_summary_token_f1": mean_summary_f1,
                "matched_summary_count": len(matched_summary_f1_scores),
            },
            "per_parameter": per_param_metrics,
        },
        "deterministic_offset_resolver_metrics": {
            "evaluated_statements": total_pred_statements,
            "resolved_count": resolver_resolved,
            "missing_count": resolver_missing,
            "duplicate_count": resolver_duplicate,
            "resolver_success_rate": (
                round(resolver_resolved / total_pred_statements, 4)
                if total_pred_statements
                else 1.0
            ),
        },
        "limitations": [
            "Dataset v2 test.jsonl consists of synthetic curated examples (22 records); human_reviewed.jsonl currently has 0 examples.",
            "Synthetic test metrics measure prompt adherence, schema/quote discipline, and parameter classification on curated distributions, not real-world production readiness.",
        ],
    }


def run_hf_inference(
    records: list[dict[str, Any]],
    base_model_id: str,
    adapter_dir: str | None = None,
    max_new_tokens: int = 1024,
) -> dict[str, str]:
    """Run deterministic HF/PEFT inference using identical prompt and decoding settings."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    tokenizer = AutoTokenizer.from_pretrained(base_model_id, trust_remote_code=False)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,
    )
    model = AutoModelForCausalLM.from_pretrained(
        base_model_id,
        quantization_config=bnb_config,
        device_map={"": 0},
        torch_dtype=torch.float16,
        trust_remote_code=False,
    )
    if adapter_dir:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter_dir)

    model.eval()
    outputs: dict[str, str] = {}
    for rec in records:
        prompt_msgs = rec["messages"][:-1]
        try:
            prompt_ids = tokenizer.apply_chat_template(
                prompt_msgs, tokenize=True, add_generation_prompt=True, enable_thinking=False
            )
        except TypeError:
            prompt_ids = tokenizer.apply_chat_template(
                prompt_msgs, tokenize=True, add_generation_prompt=True
            )
        input_tensor = torch.tensor([prompt_ids], dtype=torch.long, device=model.device)
        with torch.no_grad():
            gen = model.generate(
                input_ids=input_tensor,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id,
            )
        raw = tokenizer.decode(gen[0][len(prompt_ids) :], skip_special_tokens=True).strip()
        outputs[rec["source_record_id"]] = raw
    return outputs


def load_predictions_jsonl(path: Path) -> dict[str, str]:
    rows = load_jsonl(path)
    return {r["source_record_id"]: r["raw_output"] for r in rows}


def compare_reports(base_report: dict[str, Any], tuned_report: dict[str, Any]) -> dict[str, Any]:
    bm = base_report["model_metrics"]
    tm = tuned_report["model_metrics"]
    br = base_report["deterministic_offset_resolver_metrics"]
    tr = tuned_report["deterministic_offset_resolver_metrics"]
    return {
        "json_validity_delta": round(tm["json_validity_rate"] - bm["json_validity_rate"], 4),
        "schema_validity_delta": round(tm["schema_validity_rate"] - bm["schema_validity_rate"], 4),
        "parameter_f1_delta": round(tm["parameter_id"]["f1"] - bm["parameter_id"]["f1"], 4),
        "quote_pair_f1_delta": round(tm["quote_pair_match"]["f1"] - bm["quote_pair_match"]["f1"], 4),
        "exact_quote_accuracy_delta": round(tm["exact_quote_accuracy"] - bm["exact_quote_accuracy"], 4),
        "resolver_success_rate_delta": round(
            tr["resolver_success_rate"] - br["resolver_success_rate"], 4
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate Base vs Fine-Tuned Stage 3 Extractor.")
    parser.add_argument("--test-file", type=Path, default=DEFAULT_TEST_FILE)
    parser.add_argument("--base-model", type=str, default="Qwen/Qwen3-8B")
    parser.add_argument("--adapter-dir", type=str, default=None)
    parser.add_argument("--base-preds", type=Path, default=None)
    parser.add_argument("--tuned-preds", type=Path, default=None)
    parser.add_argument("--max-new-tokens", type=int, default=1024)
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args(argv)

    test_records = load_jsonl(args.test_file)
    allowed_params = load_allowed_parameters()

    if args.base_preds:
        base_preds = load_predictions_jsonl(args.base_preds)
    else:
        base_preds = run_hf_inference(
            test_records, args.base_model, adapter_dir=None, max_new_tokens=args.max_new_tokens
        )

    base_report = evaluate_predictions(test_records, base_preds, allowed_params)
    result: dict[str, Any] = {
        "test_file": str(args.test_file),
        "base_model": args.base_model,
        "base": base_report,
    }

    if args.tuned_preds or args.adapter_dir:
        if args.tuned_preds:
            tuned_preds = load_predictions_jsonl(args.tuned_preds)
        else:
            tuned_preds = run_hf_inference(
                test_records,
                args.base_model,
                adapter_dir=args.adapter_dir,
                max_new_tokens=args.max_new_tokens,
            )
        tuned_report = evaluate_predictions(test_records, tuned_preds, allowed_params)
        result["adapter_dir"] = args.adapter_dir or str(args.tuned_preds)
        result["fine_tuned"] = tuned_report
        result["delta_fine_tuned_minus_base"] = compare_reports(base_report, tuned_report)

    rendered = json.dumps(result, indent=2)
    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
