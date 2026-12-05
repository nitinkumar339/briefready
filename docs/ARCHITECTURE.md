# BriefReady Architecture

## 1. Product Purpose

**BriefReady** is a stateless web application for freelancers and small teams that converts raw, vague project requests (pasted from chat, email, or meeting notes) into structured, evidence-based project briefs.

Its core guarantee is **epistemic honesty**:
- Every confirmed or unclear requirement must be backed by an **exact evidence phrase** from the user's original input.
- Missing information must be flagged explicitly without fabricated evidence.
- The generated project brief must use **confirmed information only** and display `"To be confirmed"` for any unresolved field—never silently turning an assumption into a confirmed requirement.

---

## 2. System Architecture

BriefReady follows a clean two-tier client-server architecture with a strict boundary between presentation (Next.js) and AI/validation logic (FastAPI):

```text
+-----------------------------------+        HTTPS / JSON        +---------------------------------------+
|         Frontend (Vercel)         | -------------------------> |           Backend (Render)            |
|  Next.js 16 + React + TypeScript  |      POST /api/analyze     |            Python + FastAPI           |
|           Tailwind CSS            | <------------------------- |                                       |
+-----------------------------------+    Structured Brief JSON   |  1. Pydantic Request Validation       |
                                                                 |  2. Qwen 3 8B Service (Ollama)      |
|  3. Deterministic Evidence Validator  |
|  4. Brief Assembly ("To be confirmed")|
+---------------------------------------+
                    |
                    | HTTP (/api/chat)
                    v
+---------------------------------------+
|         Ollama (Qwen 3 8B)            |
+---------------------------------------+
```

---

## 3. Frontend and Backend Responsibilities

### Frontend (`frontend/`)
- **Input & Submission:** Provide an accessible workspace for pasting raw project requests and submitting them to `POST /api/analyze`.
- **Structured Display:** Render `confirmed`, `unclear`, `missing`, `questions`, `deliverables`, and `project_brief` in clear, scannable sections with highlighted evidence quotes.
- **Editing & Copy:** Allow the user to edit generated brief fields, deliverables, and questions in-memory and copy formatted output to the clipboard.
- **Type Safety:** Maintain TypeScript interfaces in `frontend/src/types/analysis.ts` aligned with the backend API contract.
- **No AI / No Direct Model Calls:** Never call Ollama or any AI service directly from the browser.

### Backend (`backend/`)
- **Request Validation:** Validate incoming payloads via Pydantic (`AnalyzeRequest`), rejecting empty/whitespace-only or oversized requests.
- **AI Orchestration:** Encapsulate all Ollama/Qwen HTTP calls inside `backend/app/services/qwen_client.py` and `analyzer.py`.
- **Deterministic Validation:** Verify AI output before returning it to the client (`evidence_validator.py` + Pydantic `AnalyzeResponse`).
- **CORS & Security:** Restrict cross-origin requests to configured frontend origins via `ALLOWED_ORIGINS`.

---

## 4. AI Analysis Workflow

1. **Receive Input:** `POST /api/analyze` receives `{ "project_request": "..." }`.
2. **Pydantic Input Check:** Trims whitespace, enforces non-empty text and max length bounds.
3. **Qwen Extraction:** The backend sends the raw request to Ollama (`/api/chat`, `qwen3:8b`) with structured-output schema constraints instructing Qwen to:
   - Classify items into `confirmed`, `unclear`, and `missing`.
   - Extract exact verbatim substrings from `project_request` as `evidence` for `confirmed` and `unclear`.
   - Generate prioritized client clarification `questions` (`high`, `medium`, `low`).
   - Propose a `deliverables` checklist marked `confirmed` or `to_be_confirmed`.
   - Draft `project_brief` using only confirmed facts, defaulting unresolved fields to `"To be confirmed"`.
4. **Deterministic Evidence Validation:** Backend post-processes and validates the AI response before serialization.
5. **Return Response:** FastAPI serializes the validated `AnalyzeResponse` as JSON.

---

## 5. Evidence Validation

Because LLMs can hallucinate quotes or promote assumptions into facts, BriefReady enforces deterministic validation in `backend/app/services/evidence_validator.py`:

1. **Verbatim Substring Check:** For every item in `confirmed` and `unclear`, the `evidence` string is checked against the original `project_request` (e.g., exact or whitespace-normalized substring match).
2. **Hallucination Handling:**
   - If a `confirmed` item lacks verifiable evidence in `project_request`, it is **demoted** to `unclear` (if partially grounded) or dropped/flagged rather than presented as confirmed.
   - If an `unclear` item lacks verifiable evidence, it is rejected or re-anchored.
3. **No Fabricated Evidence for Missing Items:** `MissingItem` has no `evidence` field by schema design.
4. **Strict Brief Guardrail:** Any `project_brief` string field that is empty, null, or unsupported by `confirmed` items is normalized to `"To be confirmed"` (and empty list fields to `["To be confirmed"]`).

---

## 6. Error Handling

| Scenario | HTTP Status | Behavior |
| --- | --- | --- |
| Blank or malformed request JSON | `422 Unprocessable Entity` | FastAPI/Pydantic returns field-level validation details. |
| Request exceeds policy limits | `400 Bad Request` | Returns structured `ErrorResponse` (`detail`, `error_code`). |
| Phase 0 unimplemented endpoint | `501 Not Implemented` | Returned by `POST /api/analyze` during Phase 0. |
| Ollama unavailable or model not installed | `503 Service Unavailable` | Returns `ErrorResponse` (`AI_SERVICE_UNAVAILABLE` or `MODEL_NOT_FOUND`). |
| Ollama timeout or invalid AI output | `502 Bad Gateway` | Backend logs/maps error safely without exposing stack traces (`AI_TIMEOUT` or `UPSTREAM_AI_ERROR`). |
| Unexpected server exception | `500 Internal Server Error` | Returns generic error message; stack traces are never exposed to clients. |

---

## 7. Security and Environment Variables

- **Backend-Only AI Configuration:** `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, and `OLLAMA_TIMEOUT` are stored only in `backend/.env` (local) and backend deployment environment variables. They are never prefixed with `NEXT_PUBLIC_` or sent to the browser.
- **Git Hygiene:** `.gitignore` excludes all `.env` and `.env*.local` files. Only `.env.example` files with placeholder values are committed.
- **CORS:** Configured in `backend/app/main.py` using `ALLOWED_ORIGINS` (e.g., `http://localhost:3000` locally, Vercel domain in production).
- **Stateless Privacy:** Requests are processed in memory and not persisted to any database in the MVP.

---

## 8. Deployment Architecture

- **Frontend -> Vercel:**
  - Root directory: `frontend`
  - Environment variable: `NEXT_PUBLIC_API_BASE_URL` pointing to the Render backend URL.
- **Backend -> Render (or compatible container host):**
  - Root directory: `backend`
  - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
  - Health check path: `/health`
  - Environment variables: `APP_ENV=production`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL=qwen3:8b`, `OLLAMA_TIMEOUT=120`, `ALLOWED_ORIGINS`.
  - **Important Deployment Note:** Local Ollama (`http://localhost:11434`) is only reachable on the developer's machine. Public cloud deployment requires either a hosted Ollama instance accessible to the deployed backend over HTTPS or a compatible hosted Qwen inference service.

---

## 9. MVP Scope and Explicitly Excluded Features

### Included in MVP
- Raw project request text input
- AI-powered classification (`confirmed`, `unclear`, `missing`) with verbatim evidence
- Prioritized client questions and deliverables checklist
- Editable project brief with `"To be confirmed"` for unresolved fields
- Copy-to-clipboard / export-friendly text formatting

### Explicitly Excluded from MVP
- Database or persistent storage
- User authentication, login, or accounts
- Saved project dashboards or history
- Payment processing or billing
- External integrations (Slack, Notion, Jira, email OAuth, etc.)
