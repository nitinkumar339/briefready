# BriefReady Architecture (Round 2)

**Team:** ChakraView  
**Product:** BriefReady

## 1. Product Purpose

BriefReady converts vague, unstructured client project requests into evidence-backed, editable draft project briefs for freelancers and small teams.

Core guarantees:
- **Deterministic Evidence Grounding:** Every `Confirmed` and `Unclear` finding must cite a verified verbatim quote from the original request with character offsets.
- **No Fabricated Evidence:** `Missing` findings never carry quotes.
- **Deterministic Conflict Detection:** `Conflict` findings are generated **only** by rule-based Python code (`validator.py`), never by an LLM.
- **Honest Draft Briefs:** The brief is assembled deterministically from `Confirmed` findings only, with `"To be confirmed"` for all unresolved fields and an explicit `"Draft, not agreed"` notice.

---

## 2. Seven-Stage Sequential Pipeline

Orchestrated in order by `backend/app/services/analysis_service.py`:

```text
Raw Request (+ optional client_answers)
  │
  ▼
[Stage 1] Classifier (LLM)               ──► domain, project_type, confidence
  │
  ▼
[Stage 2] Parameter Selector (Rules)     ──► applicable parameters from KB JSON
  │
  ▼
[Stage 3] Extractor (LLM, retry=1)       ──► statements with verbatim quotes
  │
  ▼
[Stage 4] Status Labeler (LLM, retry=1)  ──► Confirmed | Unclear | Missing
  │
  ▼
[Stage 5] Validator (Ordinary Python)    ──► quote offsets, vague terms, merge, Conflict
  │
  ▼
[Stage 6] Question Generator (LLM + KB)  ──► Blocker | Important | Optional questions
  │
  ▼
[Stage 7] Brief Generator (Python)       ──► Draft ProjectBrief ("To be confirmed")
```

---

## 3. Provider-Neutral LLM Client

All LLM calls go through `backend/app/services/llm_client.py` (`generate_json(prompt, schema)`):
- Configured via environment variables: `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_TIMEOUT`, `LLM_TEMPERATURE`.
- Uses Ollama (`/api/chat` with JSON schema constraint) during local development with `qwen3:8b`.
- Validates every LLM response with Pydantic, retries extraction and status labeling once on parse/validation failure, and downgrades failed items to `Unclear` with a warning rather than preserving invalid `Confirmed` results.

---

## 4. Knowledge Base (`backend/app/knowledge_base/`)

- `domains.json`: Supported domain/project type taxonomy (`Software & Technology -> Website`).
- `website_parameters.json`: 16 website requirement parameters with labels, applicability, default priorities, and question templates.
- `vague_terms.json`: Vague descriptors (`modern`, `user-friendly`, `fast`, `attractive`, `secure`, `professional`, `easy to use`) with context exceptions.
- `validation_rules.json`: Deterministic `conflict_pairs`, `payment_separation` (website customer checkout vs freelancer billing), and status rules.

---

## 5. Security, Privacy & Deployment Options

- **No Database / No Auth in MVP:** Requests are processed in memory and never persisted.
- **Untrusted Input Isolation:** User text is wrapped in `<untrusted_client_request>` delimiters in prompts and never logged.
- **CORS:** Restricted to `ALLOWED_ORIGINS`.

**Deployment Options (Open Decision):**
- **Option A:** Hosted LLM API via a provider adapter in `llm_client.py`.
- **Option B:** Ollama running on a public VM/GPU host reachable by the deployed backend over HTTPS.
- **Option C:** Local Ollama with a recorded demonstration, subject to organiser approval.
