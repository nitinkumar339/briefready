# AI Disclosure — BriefReady

**Team:** ChakraView  
**Product:** BriefReady

## 1. Runtime AI Model & Provider

- **Local Development Provider:** Ollama (`/api/chat`) via provider-neutral `backend/app/services/llm_client.py`.
- **Configured Model Identifier:** `qwen3:8b` (Qwen 3 8B).
- **Model Size & Quantisation:** `qwen3:8b` default Ollama tag (exact parameter count / quantisation tag such as `Q4_K_M` should be verified via `ollama show qwen3:8b` on the target demo machine before final submission; not yet verified on a running local Ollama instance in this environment).
- **Provider-Neutral Design:** All pipeline stages call `LLMClient.generate_json(prompt, schema)`. Switching providers requires only updating environment variables (`LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`) and adding an adapter in `llm_client.py`.

## 2. How AI Is Used in the Seven-Stage Pipeline

- **Stage 1 (Classifier):** LLM classifies domain and project type (`Software & Technology -> Website`) with confidence.
- **Stage 2 (Parameter Selector):** **No AI** — deterministic rules from `backend/app/knowledge_base/website_parameters.json`.
- **Stage 3 (Extractor):** LLM extracts statements with verbatim quotes and optional offsets.
- **Stage 4 (Status Labeler):** LLM assigns `Confirmed`, `Unclear`, or `Missing` (never `Conflict`).
- **Stage 5 (Validator):** **No AI** — deterministic Python verifies quotes, computes offsets, flags vague terms (`vague_terms.json`), merges duplicates, and detects conflicts (`validation_rules.json`).
- **Stage 6 (Question Generator):** LLM drafts prioritized clarification questions with deterministic KB template fallback.
- **Stage 7 (Brief Generator):** **No AI** — deterministic Python assembles the draft brief strictly from `Confirmed` findings, setting unresolved fields to `"To be confirmed"`.

## 3. External Libraries & Services

- **Backend:** FastAPI, Pydantic, Pydantic Settings, `httpx`, `python-dotenv`, Uvicorn, Pytest.
- **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS 4, ESLint.
- **Knowledge Base:** Versioned local JSON files (`domains.json`, `website_parameters.json`, `vague_terms.json`, `validation_rules.json`).

## 4. AI Coding Assistance & Reused Templates

- Standard Next.js, FastAPI, Pydantic, and Tailwind CSS patterns were used for project scaffolding.
- AI coding assistance was used during architecture upgrade, boilerplate generation, and test authoring, with all deterministic validation rules, schemas, and tests reviewed and executed against the repository.
