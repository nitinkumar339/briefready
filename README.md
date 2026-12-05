# BriefReady

**Team:** ChakraView

BriefReady is a web application for freelancers and small teams that converts raw, vague project requests (from chat, email, or notes) into structured, evidence-based project briefs.

> **Current Status:** Backend Qwen 3 8B (Ollama) integration and deterministic evidence validation are implemented. Full frontend UI is scheduled for Phase 1.

## Core Principles

- **Evidence-Backed Classification:** Requirements are classified into `confirmed`, `unclear`, and `missing`. Confirmed and unclear items cite exact phrases from the original request.
- **No Fabricated Evidence:** Missing items never invent evidence.
- **Honest Briefs:** The editable project brief uses confirmed information only and displays `"To be confirmed"` for any unresolved field.

## Tech Stack

- **Frontend:** Next.js 16, React, TypeScript, Tailwind CSS (Target: Vercel)
- **Backend:** Python, FastAPI, Pydantic (Target: Render)
- **AI:** Qwen 3 8B (`qwen3:8b`) running locally via Ollama (backend-only)

## Repository Structure

```text
briefready/
├── frontend/                 # Next.js 16 + TypeScript + Tailwind CSS
│   ├── src/
│   │   ├── app/              # App Router pages and layout
│   │   ├── components/       # UI components (Phase 1+)
│   │   ├── lib/              # Typed API client
│   │   └── types/            # TypeScript API contract types
│   ├── .env.example
│   ├── package.json
│   └── tsconfig.json
├── backend/                  # Python + FastAPI
│   ├── app/
│   │   ├── api/              # Route handlers (/health, /api/analyze)
│   │   ├── core/             # Environment config & CORS
│   │   ├── schemas/          # Pydantic request/response models
│   │   ├── services/         # Qwen client (Ollama), analyzer, evidence validator
│   │   └── main.py           # FastAPI entry point
│   ├── tests/                # Backend test suite
│   ├── .env.example
│   └── requirements.txt
├── docs/
│   ├── ARCHITECTURE.md       # System design, AI workflow, security, deployment
│   ├── API_CONTRACT.md       # POST /api/analyze contract & examples
│   ├── SETUP.md              # Local setup and API testing guide
│   └── TEAM_TASKS.md         # Workstreams, folder ownership, GitHub workflow
├── .gitignore
└── README.md
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [API Contract](docs/API_CONTRACT.md)
- [Local Setup Guide](docs/SETUP.md)
- [Team Tasks & GitHub Workflow](docs/TEAM_TASKS.md)
