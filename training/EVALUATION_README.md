# BriefReady Stage 3 Extractor — Base vs. Fine-Tuned Evaluation Guide

## Purpose
`training/evaluate_extractor.py` compares the pretrained `Qwen/Qwen3-8B` base model against a fine-tuned LoRA adapter under **identical**:
- Held-out test examples (`training/extractor_dataset_v2/test.jsonl`, `22` records)
- Production Stage 3 prompts (`messages[1]["content"]`, generated via `build_extractor_prompt`)
- Deterministic decoding settings (`temperature=0.0`, `do_sample=False`, `max_new_tokens=1024`)
- Output contract (`ExtractionOutput`: `{"statements": [{"parameter_id", "quote", "quote_start": null, "quote_end": null, "summary"}]}`)

## Metrics Reported (Model vs. Backend Resolver Separated)

### A. Model Extraction Metrics
- **JSON Validity Rate**: Fraction of test examples returning parseable JSON.
- **Schema Validity Rate**: Fraction of test examples validating against `ExtractionOutput` with canonical KB `parameter_id`s.
- **Parameter ID Precision / Recall / F1** (micro + per-parameter breakdown).
- **Exact Quote Accuracy & Quote Precision / Recall / F1** (exact `(parameter_id, quote)` matching against gold statements).
- **Summary Quality**: Non-empty summary rate, non-verbatim rate (`summary != quote`), and token-overlap sanity metrics.
- **Missing & Hallucinated Statements**:
  - `missing_statements`: Gold statements missed by the model.
  - `hallucinated_statements`: Predicted statements whose `quote` does not appear verbatim in `<untrusted_client_request>` or uses an invalid `parameter_id`.

### B. Deterministic Backend Offset Resolver Metrics (Separate)
- Runs `backend/app/pipeline/extractor.py:_resolve_statement_quote_with_reason` on all model-predicted statements:
  - `unique_resolved`: Quotes occurring once that resolved deterministically (`source_text[start:end] == quote`).
  - `rejected_missing`: Quotes absent from `<untrusted_client_request>`.
  - `rejected_duplicate`: Ambiguous repeated quotes without valid offset hints (never guessed).
  - `offset_exactness_rate`: Fraction of resolved spans satisfying `source_text[start:end] == quote`.

## Usage
```bash
# Evaluate base vs fine-tuned adapter on HuggingFace (GPU)
python training/evaluate_extractor.py \
  --test-file training/extractor_dataset_v2/test.jsonl \
  --base-model Qwen/Qwen3-8B \
  --adapter-dir /path/to/briefready_qwen3_8b_extractor_lora \
  --output-json training/eval_report.json

# Evaluate pre-generated prediction JSONL files offline (CPU)
python training/evaluate_extractor.py \
  --test-file training/extractor_dataset_v2/test.jsonl \
  --base-preds base_preds.jsonl \
  --tuned-preds tuned_preds.jsonl \
  --output-json training/eval_report.json
```

## Limitations
- `test.jsonl` (`22` records) is synthetic (`programmatically_verified_synthetic`), not human-reviewed production traffic.
- Passing synthetic evaluation is necessary for regression checking, **not** sufficient proof of real-world generalization.
