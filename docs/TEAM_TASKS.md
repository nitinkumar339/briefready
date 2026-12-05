# BriefReady Team Tasks & GitHub Collaboration Guide

This document divides MVP development into independent workstreams with clear folder ownership and GitHub collaboration rules so contributors can work in parallel without merge conflicts.

> **Note:** No workstreams are pre-assigned to named individuals in Phase 0. Contributors should claim a workstream when Phase 1 begins.

---

## 1. Workstream Boundaries & Folder Ownership

### Workstream A — Frontend UI, Editing & Copy
- **Owned Paths:**
  - `frontend/src/app/`
  - `frontend/src/components/`
  - `frontend/src/lib/` (excluding breaking changes to `frontend/src/types/analysis.ts`)
- **Responsibilities:**
  - Raw project request input form, loading/error states, and sample request helper
  - Evidence-highlighted views for `confirmed`, `unclear`, and `missing` items
  - Prioritized `questions` and `deliverables` checklist UI
  - Editable `project_brief` view preserving `"To be confirmed"` for unresolved fields
  - Copy-to-clipboard / formatted brief export
- **Integration Dependencies:**
  - Depends on `frontend/src/types/analysis.ts` and `POST /api/analyze` contract in `docs/API_CONTRACT.md`.
  - Can develop against typed mock fixtures locally until Workstream B/C completes the live endpoint.

### Workstream B — Backend API, Config & Validation
- **Owned Paths:**
  - `backend/app/main.py`
  - `backend/app/api/`
  - `backend/app/core/`
  - `backend/app/schemas/`
  - `backend/app/services/evidence_validator.py`
  - `backend/tests/` (API & validation tests)
- **Responsibilities:**
  - Request validation, structured error handling, and CORS configuration
  - Deterministic evidence validation (verifying `confirmed` and `unclear` `evidence` substrings exist in `project_request`)
  - Enforcing `"To be confirmed"` defaults in `project_brief`
  - Unit and integration tests for edge cases and contract compliance
- **Integration Dependencies:**
  - Exposes `run_analysis(project_request)` interface consumed by `backend/app/api/routes.py`.
  - Must keep `backend/app/schemas/analysis.py` synchronized with `frontend/src/types/analysis.ts` and `docs/API_CONTRACT.md`.

### Workstream C — AI Prompting & Gemini Service
- **Owned Paths:**
  - `backend/app/services/gemini_client.py`
  - `backend/app/services/analyzer.py`
  - `backend/tests/` (AI service unit tests with mocked Gemini responses)
- **Responsibilities:**
  - Gemini API integration using `google-genai` and `settings.gemini_api_key`
  - Structured output prompt engineering for classification (`confirmed`, `unclear`, `missing`), prioritized `questions`, `deliverables`, and `project_brief`
  - Upstream timeout, retry, and malformed-response error handling
- **Integration Dependencies:**
  - Returns `AnalyzeResponse`-compatible data into `evidence_validator.py` (Workstream B).
  - Never imports or exposes keys to `frontend/`.

### Workstream D — Documentation, QA & Deployment
- **Owned Paths:**
  - `docs/`
  - `README.md`
  - `.gitignore`
  - Deployment configuration (Vercel & Render settings)
- **Responsibilities:**
  - Keep `docs/API_CONTRACT.md` and `docs/ARCHITECTURE.md` aligned with any approved contract changes
  - End-to-end verification across frontend (Vercel) and backend (Render)
  - Verify `.env` exclusions and zero leaked secrets

---

## 2. GitHub Collaboration Workflow

### Branching Strategy
- **`main`:** Protected integration branch. Always kept deployable; no direct commits after Phase 0.
- **Feature Branches:** Branch off `main` using descriptive names:
  - `feat/<workstream>-<short-description>` (e.g., `feat/frontend-brief-editor`, `feat/backend-evidence-validator`)
  - `fix/<scope>-<short-description>` (e.g., `fix/api-cors-headers`)
  - `docs/<short-description>` (e.g., `docs/update-api-examples`)

### Pull Request (PR) Workflow
1. Pull latest `main` before starting a new branch.
2. Make changes strictly within your workstream's owned folders whenever possible.
3. Run local checks (lint/typecheck for frontend, tests/lint for backend) before opening a PR.
4. Open a PR targeting `main` with:
   - Summary of changes
   - Verification steps run
   - Note of any contract or shared-file changes
5. Require at least one peer review before merging into `main`.

### Commit Message Conventions
Follow **Conventional Commits**:
- `feat: add editable project brief component`
- `fix: normalize whitespace in evidence substring check`
- `docs: clarify 502 error response in API contract`
- `chore: update backend requirements`

### Integration Rules (Avoiding Conflicts)
1. **Contract Changes Require Coordination:** Any change to `backend/app/schemas/analysis.py`, `frontend/src/types/analysis.ts`, or `docs/API_CONTRACT.md` must be agreed upon and updated together in a dedicated PR before workstreams build against it.
2. **Respect Folder Ownership:** Do not refactor another workstream's files inside an unrelated feature PR.
3. **Never Commit Secrets:** Verify `git status` and `git diff` before pushing to ensure no `.env` or `.env.local` files are staged.
