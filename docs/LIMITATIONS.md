# Known Limitations — BriefReady

## 1. Supported Input
- Maximum input length is **5,000 characters** (`AnalyzeRequest.text`). Longer documents must be summarized or trimmed before submission.
- Input is assumed to be plain text (pasted from chat, email, or notes). File uploads (PDF, DOCX, images) are not supported in the MVP.

## 2. Supported Project Type
- The MVP supports **Software & Technology → Website** projects (`domains.json`).
- Requests for mobile apps, desktop software, hardware, or non-software work are flagged as outside MVP scope or low-confidence rather than forced into website parameters.

## 3. AI Reliability Limitations
- Local `qwen3:8b` output quality depends on hardware and prompt adherence.
- If Stage 3 (Extractor) or Stage 4 (Status Labeler) fails schema validation after one automatic retry, affected findings are conservatively downgraded to `Unclear` with a pipeline warning rather than silently accepted as `Confirmed`.
- Because Stage 5 (`validator.py`) enforces verbatim substring matching, paraphrased quotes from the LLM are rejected rather than trusted.

## 4. Conflict Detection Limitations
- Stage 5 conflict detection relies on rule-based keyword pairs in `backend/app/knowledge_base/validation_rules.json`.
- Subtle semantic contradictions not covered by configured `conflict_pairs` may not be flagged automatically and require human review.

## 5. Deployment Limitations
- Local Ollama (`http://localhost:11434`) is not reachable from a public cloud backend such as Render.
- Public deployment requires either a hosted LLM API, an Ollama instance on a public VM/GPU host, or an approved local Ollama demo.

## 6. Privacy & Storage Limitations
- BriefReady is stateless in the MVP: there is no database, user authentication, or saved project history.
- Refreshing or closing the browser clears the current session's analysis and edits unless copied/exported first.
- Users are warned in the UI that AI-generated findings require human review before client agreement.
