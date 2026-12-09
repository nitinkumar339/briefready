# BriefReady Production Deployment Guide

## Architecture Overview
- **Backend (`backend/`)**: Containerized FastAPI application (`backend/Dockerfile`) deployed via `render.yaml` on Render.
  - Exposes `GET /health` -> `{"status": "ok"}`.
  - Runs `validate_startup_state()` on lifespan startup, verifying production config and all knowledge-base JSON files.
  - Connects to Google's Gemini API (`LLM_PROVIDER=gemini`, default `LLM_MODEL=gemini-3.8-flash`) using `GEMINI_API_KEY` exclusively on the server.
- **Frontend (`frontend/`)**: Next.js 16 application (e.g., Vercel) communicating with the backend via `NEXT_PUBLIC_API_BASE_URL`.
  - Never receives or stores `GEMINI_API_KEY`.

---

## Required Render Environment Variables (`briefready-backend`)

| Variable | Example / Default | Required | Notes |
|---|---|---|---|
| `APP_ENV` | `production` | Yes | Enables strict startup config validation |
| `LLM_PROVIDER` | `gemini` | Yes | Supports `gemini` or `ollama` |
| `LLM_MODEL` | `gemini-3.8-flash` | Yes | Default Gemini model |
| `GEMINI_API_KEY` | *(secret)* | Yes (when `gemini`) | Set in Render dashboard (`sync: false`); never commit |
| `GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com` | Yes (when `gemini`) | Non-localhost HTTPS endpoint |
| `LLM_TIMEOUT` | `120` | Recommended | Request timeout in seconds |
| `LLM_TEMPERATURE` | `0` | Recommended | Deterministic extraction/classification |
| `LLM_THINK` | `false` | Recommended | Used when provider is `ollama` |
| `LLM_MAX_RETRIES` | `2` | Recommended | Bounded retries for `429` / transient `5xx` |
| `LLM_RETRY_BACKOFF_SECONDS` | `1.0` | Recommended | Exponential backoff base delay |
| `QUESTION_LLM_PHRASING_ENABLED` | `false` | Recommended | Keeps Stage 6 deterministic KB templates |
| `MAX_INPUT_CHARS` | `5000` | Recommended | Request text limit |
| `MAX_CLIENT_ANSWERS` | `20` | Recommended | Client answer count limit |
| `MAX_CLIENT_ANSWER_CHARS` | `2000` | Recommended | Per-answer character limit |
| `MAX_TOTAL_CLIENT_ANSWER_CHARS` | `10000` | Recommended | Combined client answer limit |
| `ALLOWED_ORIGINS` | `https://your-frontend.vercel.app` | Yes | Explicit origin(s), comma-separated, no `*` or localhost |

---

## Required Frontend Environment Variables (`frontend/`)

| Variable | Example | Notes |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | `https://briefready-backend.onrender.com` | Public URL of deployed FastAPI backend |

---

## Deployment Verification Steps (Post-Deploy)
1. Confirm Render build succeeds with `backend/Dockerfile` and `/health` returns HTTP `200` `{"status": "ok"}`.
2. Confirm startup logs show no `ValueError` from `validate_production_config()`.
3. Open the deployed frontend and run a sample analysis against `/api/analyze` and export via `/api/briefs`.
4. Verify no secrets appear in browser network responses or server error logs.
