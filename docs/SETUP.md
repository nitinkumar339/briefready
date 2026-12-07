# BriefReady Local Setup Guide

## Prerequisites

- **Git** (2.40+)
- **Node.js** (20+ LTS) and `npm`
- **Python** (3.11+) and `pip`
- **Ollama** (local LLM runtime) with **Qwen 3 8B** (`qwen3:8b`) pulled locally

---

## 1. Clone the Repository

```bash
git clone <your-github-repo-url>
cd briefready
```

---

## 2. Ollama & Qwen 3 8B Setup

Install Ollama from [ollama.com](https://ollama.com), then download the Qwen 3 8B model:

```bash
ollama pull qwen3:8b
```

Start the Ollama service (if not already running in the background):

```bash
ollama serve
```

Verify Ollama is reachable at `http://localhost:11434`.

---

## 3. Backend Setup (`backend/`)

Create a virtual environment, install dependencies, and configure `.env`:

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Open `backend/.env` and set your local values:
```env
APP_ENV=development
LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:11434
LLM_MODEL=qwen3:8b
LLM_TIMEOUT=120
LLM_TEMPERATURE=0.1
MAX_INPUT_CHARS=5000
ALLOWED_ORIGINS=http://localhost:3000
```

> **Security:** Never commit `backend/.env`. Keep `backend/.env.example` free of real credentials.

### Run the Backend Server

From `backend/` with the virtual environment activated:
```bash
uvicorn app.main:app --reload --port 8000
```

- Health check: `http://localhost:8000/health`
- Interactive Swagger docs: `http://localhost:8000/docs`

---

## 4. Frontend Setup (`frontend/`)

Open a new terminal in `frontend/`:

```bash
cd frontend
npm install
```

Copy the environment template:

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env.local
```

**macOS / Linux:**
```bash
cp .env.example .env.local
```

Verify `frontend/.env.local` points to your local backend:
```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

### Run the Frontend Dev Server

```bash
npm run dev
```

Open `http://localhost:3000` in your browser.

---

## 5. Testing the API

### Run Automated Unit Tests (Mocked Ollama)

From `backend/`:
```bash
python -m pytest -v
```

### Run Manual Local Ollama Integration Test

With `ollama serve` running and `qwen3:8b` pulled:
```bash
python tests/manual_ollama_test.py
```

### Health Check

**PowerShell:**
```powershell
Invoke-RestMethod -Uri "http://localhost:8000/health" -Method Get
```

**curl:**
```bash
curl http://localhost:8000/health
```

Expected response:
```json
{"status":"ok"}
```

### Analyze Endpoint (`POST /api/analyze`)

**PowerShell:**
```powershell
Invoke-RestMethod -Uri "http://localhost:8000/api/analyze" `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"text": "We need a marketing website for our bakery."}'
```

**curl:**
```bash
curl -X POST http://localhost:8000/api/analyze \
  -H "Content-Type: application/json" \
  -d '{"text": "We need a marketing website for our bakery."}'
```

> **Note:** Ensure Ollama is running locally with `qwen3:8b` pulled before calling `POST /api/analyze`. Blank requests return `422 Unprocessable Entity`.
