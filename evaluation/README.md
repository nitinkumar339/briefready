# BriefReady Evaluation Suite

This directory contains the evaluation dataset and metrics script for measuring BriefReady's extraction, gap-detection, and evidence-grounding quality.

## Files

- `sample_requests.json` — 22 website project requests spanning four categories (`vague`, `incomplete`, `contradictory`, `well_structured`), tagged by `source` (`real_anonymised` or `team_written`).
- `labelled_outputs.json` — Reference expected classifications and gap parameters for evaluation.
- `metrics.py` — Computes extraction precision/recall, gap precision/recall, evidence accuracy, and unsupported-confirmation count, reporting `real_anonymised` and `team_written` groups separately.

## Running

From `backend/` (with `PYTHONPATH=.`):

```bash
python ../evaluation/metrics.py
```

To run full live evaluation against local Ollama (`qwen3:8b`), feed `analyze_project_request(sample["text"])` outputs into `evaluate_predictions()`.
