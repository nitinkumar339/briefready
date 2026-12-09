# BriefReady Stage 3 Extractor Dataset v2 (Improved) — Validation Report

## 1. Overview & Provenance Breakdown

| Dataset File | Records | Statements | Empty Examples | Provenance | Annotation Status |
|---|---:|---:|---:|---|---|
| `train.jsonl` | 86 | 331 | 3 | `synthetic` | `programmatically_verified_synthetic` |
| `validation.jsonl` | 22 | 80 | 1 | `synthetic` | `programmatically_verified_synthetic` |
| `test.jsonl` | 22 | 86 | 1 | `synthetic` | `programmatically_verified_synthetic` |
| `external_weakly_labelled.jsonl` | 35 | 134 | 0 | `external_weakly_labelled` | `proposed_not_human_approved` |
| `human_reviewed.jsonl` | 0 | 0 | 0 | `human_reviewed` | N/A |

- **Strict Provenance Separation**: Synthetic, `external_weakly_labelled`, and `human_reviewed` records are stored in separate files and tagged explicitly. No synthetic or proposed external annotations were relabeled as human-reviewed.
- **Archive**: `briefready_extractor_dataset_v2_improved.zip`

## 2. Improvements Applied Over Draft v2

1. **Production Prompt Alignment**: Replaced the draft short user prompt (which contradicted null targets by asking for offsets) with the exact production `build_extractor_prompt()` output from `backend/app/prompts/stage_prompts.py`.
2. **Null Offsets Contract**: All `497` statements across `train`/`validation`/`test` (and `134` in `external_weakly_labelled.jsonl`) emit `quote_start: null, quote_end: null` so deterministic backend offset resolution (`extractor.py`) computes exact spans at runtime.
3. **Concise Grounded Summaries**: Replaced verbatim `summary == quote` copies (`484/484` in draft v2) with concise paraphrased requirement summaries strictly grounded in each quote.
4. **Edge-Case Coverage**: Added curated synthetic examples for empty/negative outputs (`{"statements": []}`), prompt-injection resilience (`<untrusted_client_request>`), vague terms, conflict pairs, repeated phrases, and `client_answer` scoped inputs.

## 3. Parameter Distribution (`train` / `validation` / `test`)

| Parameter ID | Train | Validation | Test |
|---|---:|---:|---:|
| `budget` | 23 | 8 | 6 |
| `content_responsibility` | 16 | 4 | 4 |
| `design_direction` | 18 | 8 | 4 |
| `features` | 25 | 6 | 8 |
| `hosting_and_deployment` | 23 | 6 | 4 |
| `integrations` | 22 | 7 | 4 |
| `maintenance` | 28 | 5 | 3 |
| `pages_and_scope` | 18 | 2 | 4 |
| `payment_gateway` | 27 | 5 | 8 |
| `project_objective` | 20 | 3 | 6 |
| `responsive_requirements` | 16 | 5 | 7 |
| `target_audience` | 22 | 3 | 5 |
| `technology_constraints` | 18 | 2 | 5 |
| `timeline` | 17 | 6 | 6 |
| `user_authentication` | 15 | 4 | 4 |
| `website_type` | 23 | 6 | 8 |

## 4. Limitations
- All `130` `train`/`validation`/`test` records are synthetic (`programmatically_verified_synthetic`), not human-reviewed ground truth.
- `external_weakly_labelled.jsonl` (`35` records) remains `proposed_not_human_approved` and is excluded from the synthetic training splits.
