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
cd backend
Copy-Item .env.example .env
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Verify API health (does not require Ollama):
```powershell
Invoke-RestMethod -Uri "http://localhost:8000/health" -Method Get
```

### 3. Run Frontend (`frontend/`)
```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

### 4. Run Tests
```powershell
cd backend
python -m pytest -v
```

## Environment Variables (`backend/.env.example`)

| Variable | Default (Dev) | Production Requirement |
| --- | --- | --- |
| `APP_ENV` | `development` | Set to `production` |
| `LLM_PROVIDER` | `ollama` | `ollama` (hosted adapter requires `llm_client.py` extension) |
| `LLM_BASE_URL` | `http://localhost:11434` | Must be a reachable `https://` (or `http://`) non-localhost URL |
| `LLM_MODEL` | `qwen3:8b` | Installed Ollama model tag (e.g., `qwen3:8b`) |
| `LLM_TIMEOUT` | `120` | Request timeout in seconds per LLM call |
| `LLM_TEMPERATURE` | `0.1` | Low temperature for deterministic extraction |
| `MAX_INPUT_CHARS` | `5000` | Input limit setting (schema currently enforces `5000`) |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | Explicit frontend origin(s), comma-separated; no `*` or `localhost` |

## Production Deployment (Render + Remote Ollama)

- **Backend Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (packaged in `backend/Dockerfile` and `render.yaml`)
- **Health Check Path:** `/health` (returns `200 {"status": "ok"}` independently of Ollama)
- **Ollama Hosting Notes & Limitations:** Localhost Ollama is unreachable from Render. Public Ollama hosting requires a GPU/RAM-capable host over HTTPS with network/IP/proxy access controls (`LLMClient` does not currently send proxy auth headers). See [Limitations](docs/LIMITATIONS.md) for deployment and hardware constraints.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [API Contract](docs/API_CONTRACT.md)
- [Setup Guide](docs/SETUP.md)
- [Team Tasks](docs/TEAM_TASKS.md)
- [AI Disclosure](docs/AI_DISCLOSURE.md)
- [Limitations](docs/LIMITATIONS.md)
