# BriefReady Stage 3 Extractor — Qwen3-8B QLoRA Training Guide (Kaggle T4)

## Target Hardware & Expected GPU Memory Budget
- **Target GPU**: Single NVIDIA Tesla T4 (`14.56 GB` usable VRAM on Kaggle). Multi-GPU / DDP is NOT used (`device_map={"": 0}`).
- **Expected VRAM Breakdown (`max_seq_length=2048`, `per_device_train_batch_size=1`, `grad_accum=8`)**:
  - 4-bit NF4 base weights (`Qwen/Qwen3-8B`): `~5.5 – 6.0 GB`
  - LoRA adapters (`r=16, alpha=32`, `fp16`) + `paged_adamw_8bit` states: `~0.6 – 1.0 GB`
  - Activations with `gradient_checkpointing=True` & `fp16=True`: `~2.5 – 4.0 GB`
  - **Expected Peak VRAM**: **`~9.5 – 11.5 GB`** (leaving `~3+ GB` safety headroom under `14.56 GB`).

## Reproducibility Settings
- Fixed seed: `20261209` (`random`, `numpy`, `torch`, `torch.cuda.manual_seed_all`, `transformers.set_seed`).
- Assistant-only loss masking: system and user prompt tokens are masked with `-100` so cross-entropy loss is computed **only** on assistant JSON output tokens (`{"statements": [...]}` with `quote_start: null, quote_end: null`).
- Data hygiene:
  - Uses **only** `train.jsonl` (`86` synthetic rows) and `validation.jsonl` (`22` synthetic rows) from `briefready_extractor_dataset_v2_improved.zip`.
  - `test.jsonl` (`22` rows) is never loaded during training or hyperparameter tuning.
  - `external_weakly_labelled.jsonl` (`35` proposed rows) is excluded from training splits.

## How to Upload & Run on Kaggle
1. Create a new Kaggle Dataset (private) and upload `training/extractor_dataset_v2/briefready_extractor_dataset_v2_improved.zip`.
2. Create a new Kaggle Notebook -> **Settings > Accelerator: GPU T4 x1** (not P100, not T4 x2) -> **Internet: On** (to download `Qwen/Qwen3-8B` and install pinned packages).
3. Import `training/kaggle_qwen3_8b_extractor.ipynb` and attach your uploaded dataset.
4. Run cells sequentially from top to bottom:
   - Cell 1 verifies single-T4 GPU and installs `requirements-kaggle.txt` pins.
   - Cell 2–3 load `train.jsonl` / `validation.jsonl` (asserting `test.jsonl` is untouched and `quote_start`/`quote_end` are `null`).
   - Cell 4–5 apply `Qwen/Qwen3-8B` chat template with verified assistant-only `-100` label masking.
   - Cell 6 configures 4-bit NF4 QLoRA + `fp16` (`T4` Turing architecture) and runs training with periodic checkpointing + VRAM logging.
   - Cell 7 exports the LoRA adapter (`briefready_qwen3_8b_extractor_lora/`) and zips it for evaluation.

## Failure & OOM Handling
- **CUDA Out-of-Memory (`torch.cuda.OutOfMemoryError`)**:
  1. Reduce `MAX_SEQ_LENGTH` from `2048` to `1536` (only if no training prompt exceeds `1536` tokens — check the token-length histogram printed in Cell 5).
  2. Reduce LoRA target modules to `["q_proj", "k_proj", "v_proj", "o_proj"]` or rank `r=8`.
  3. Restart Kaggle session to clear fragmented CUDA allocations before retrying.
- **Warning**: Low training loss on `86` synthetic examples does **not** prove production readiness; always run `training/evaluate_extractor.py` on the held-out `test.jsonl` and real client requests before considering integration.
