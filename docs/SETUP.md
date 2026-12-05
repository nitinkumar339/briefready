# BriefReady Local Setup Guide

## Prerequisites

- **Git** (2.40+)
- **Node.js** (20+ LTS) and `npm`
- **Python** (3.11+) and `pip`
- A **Gemini API key** (required in Phase 1+ for live AI analysis; not required for Phase 0 structure checks)

---

## 1. Clone the Repository

```bash
git clone <your-github-repo-url>
cd briefready
```

---

## 2. Backend Setup (`backend/`)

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
GEMINI_API_KEY=your_actual_gemini_api_key
GEMINI_MODEL=gemini-2.5-flash
ALLOWED_ORIGINS=http://localhost:3000
```

> **Security:** Never commit `backend/.env` or paste real keys into `backend/.env.example`.

### Run the Backend Server

From `backend/` with the virtual environment activated:
```bash
uvicorn app.main:app --reload --port 8000
```

- Health check: `http://localhost:8000/health`
- Interactive Swagger docs: `http://localhost:8000/docs`

---

## 3. Frontend Setup (`frontend/`)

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

## 4. Testing the API

### Health Check

**PowerShell:**
```powershell
Invoke-RestMethod -Uri "http://localhost:8000/health" -Method Get
```

**curl:**
```bash
curl http://localhost:8000/health
```

Expected response in Phase 0:
```json
{"status":"ok","phase":"0"}
```

### Analyze Endpoint (`POST /api/analyze`)

**PowerShell:**
```powershell
Invoke-RestMethod -Uri "http://localhost:8000/api/analyze" `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"project_request": "We need a marketing website for our bakery."}'
```

**curl:**
```bash
curl -X POST http://localhost:8000/api/analyze \
  -H "Content-Type: application/json" \
  -d '{"project_request": "We need a marketing website for our bakery."}'
```

> **Note:** In Phase 0, `POST /api/analyze` is a contract placeholder and returns `501 Not Implemented` (or `422 Unprocessable Entity` if `project_request` is blank). Full AI analysis is implemented in later phases.
