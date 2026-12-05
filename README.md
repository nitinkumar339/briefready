# BriefReady

**Team:** ChakraView

BriefReady is an evidence-first web application for freelancers and small teams that converts raw, vague client project requests into structured, editable draft project briefs.

## Key Features

- **Seven-Stage Sequential Pipeline:** Classifier → Rule-based Parameter Selector → Extractor → Status Labeler → Deterministic Validator → Question Generator → Template Brief Generator.
- **Verified Evidence Grounding:** `Confirmed` and `Unclear` findings cite exact quotes and character offsets from the original request; `Missing` items never fabricate evidence.
- **Deterministic Conflict & Vague-Term Checks:** Conflicts are detected exclusively in Python using `validation_rules.json`, and subjective descriptors are flagged via `vague_terms.json`.
- **Interactive Review & Re-Analysis:** Edit or dismiss findings, supply client clarification answers to re-run validation, edit the `"Draft, not agreed"` brief (`"To be confirmed"` for unresolved fields), and copy questions or formatted briefs.

## Tech Stack

- **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS 4
- **Backend:** Python, FastAPI, Pydantic, `httpx`
- **AI:** Provider-neutral `llm_client.py` (Qwen 3 8B via local Ollama in development)
- **Knowledge Base:** Versioned JSON files (`backend/app/knowledge_base/`)
- **Testing:** Pytest, ESLint, TypeScript

## Quick Start

### 1. Start Ollama with Qwen 3 8B
```bash
ollama pull qwen3:8b
ollama serve
```

### 2. Run Backend (`backend/`)
```powershell
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

### 3. Run Frontend (`frontend/`)
```powershell
Copy-Item .env.example .env.local
npm install
npm run dev
```

### 4. Run Tests
```powershell
cd backend
python -m pytest -v
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [API Contract](docs/API_CONTRACT.md)
- [Setup Guide](docs/SETUP.md)
- [Team Tasks](docs/TEAM_TASKS.md)
- [AI Disclosure](docs/AI_DISCLOSURE.md)
- [Limitations](docs/LIMITATIONS.md)
