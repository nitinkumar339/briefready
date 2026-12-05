# BriefReady Team Tasks & GitHub Collaboration Guide

**Team:** ChakraView  
**Product:** BriefReady

This document divides MVP development into six role-aligned workstreams with explicit folder ownership, expected deliverables, branch names, and integration dependencies so contributors can work in parallel without merge conflicts.

---

## 1. Team Roles, Folder Ownership & Workstreams

### 1. Arnav Sachan — Team Lead, Product Owner and Integration
- **Branch Name:** `feat/integration-orchestration`
- **Owned Paths:**
  - `backend/app/main.py`
  - `backend/app/core/`
  - `README.md`
  - `.gitignore`
- **Responsibilities:**
  - Coordinate sprint milestones, PR reviews, and contract alignment across frontend, backend, and AI/NLP
  - Maintain FastAPI application wiring, CORS configuration (`ALLOWED_ORIGINS`), and environment configuration
  - Manage end-to-end integration between Vercel (frontend) and Render (backend)
- **Expected Deliverables:**
  - Verified `main` branch integration and release readiness
  - Production-ready CORS and environment configuration across Vercel and Render
  - Cross-module contract sign-off for `POST /api/analyze`
- **Integration Dependencies:**
  - Coordinates with **Piyush Singh** on `backend/app/api/` and **Ashutosh Kumar** on `NEXT_PUBLIC_API_BASE_URL` and CORS origins.

---

### 2. Ashutosh Kumar — Frontend Developer
- **Branch Name:** `feat/frontend-ui`
- **Owned Paths:**
  - `frontend/src/app/`
  - `frontend/src/components/`
  - `frontend/src/lib/`
  - `frontend/src/types/`
- **Responsibilities:**
  - Build the raw project request input form, loading states, and error handling UI
  - Render `confirmed`, `unclear`, and `missing` classifications with highlighted evidence quotes
  - Implement prioritized `questions` and `deliverables` checklist views
  - Build the editable `project_brief` view preserving `"To be confirmed"` for unresolved fields, plus copy-to-clipboard functionality
  - Keep `frontend/src/types/analysis.ts` synchronized with `docs/API_CONTRACT.md`
- **Expected Deliverables:**
  - Responsive Next.js 16 + Tailwind CSS workspace connected to `POST /api/analyze`
  - Editable brief and one-click copy/export experience
  - Clean `npm run lint` and `npm run build` checks
- **Integration Dependencies:**
  - Depends on **Piyush Singh** for the `POST /api/analyze` endpoint and **Jitin Rajput** for UI/UX layout and copy guidelines.
  - Can develop against typed mock fixtures matching `frontend/src/types/analysis.ts` until the live backend is ready.

---

### 3. Piyush Singh — Backend Developer
- **Branch Name:** `feat/backend-api-validation`
- **Owned Paths:**
  - `backend/app/api/`
  - `backend/app/schemas/`
  - `backend/app/services/evidence_validator.py`
  - `backend/requirements.txt`
- **Responsibilities:**
  - Maintain Pydantic request/response models in `backend/app/schemas/analysis.py`
  - Implement `POST /api/analyze` route handling and structured HTTP error responses (`400`, `422`, `502`, `500`)
  - Implement deterministic evidence validation in `evidence_validator.py` (verifying `confirmed` and `unclear` `evidence` substrings exist in `project_request`, preventing fabricated evidence for `missing`, and enforcing `"To be confirmed"` in `project_brief`)
- **Expected Deliverables:**
  - Validated `POST /api/analyze` endpoint integrating `analyzer.py` and `evidence_validator.py`
  - Deterministic evidence guardrail passing unit and contract tests
- **Integration Dependencies:**
  - Consumes `run_analysis()` / Qwen structured output from **Rudransh Singh**.
  - Must coordinate any schema changes with **Ashutosh Kumar** (`frontend/src/types/analysis.ts`) and **Jitin Rajput** (`docs/API_CONTRACT.md`).

---

### 4. Rudransh Singh — AI/NLP Developer
- **Branch Name:** `feat/ai-qwen-pipeline`
- **Owned Paths:**
  - `backend/app/services/qwen_client.py`
  - `backend/app/services/analyzer.py`
- **Responsibilities:**
  - Implement backend-only Qwen 3 8B integration via Ollama (`/api/chat`) using `httpx` and `settings.ollama_base_url` / `settings.ollama_model`
  - Design structured-output prompts for classifying `confirmed`, `unclear`, and `missing` items with exact verbatim evidence phrases
  - Generate prioritized `questions`, `deliverables`, and `project_brief` drafts without converting assumptions into confirmed facts
  - Handle Ollama unavailability, model-not-found, timeouts, and malformed JSON responses gracefully
- **Expected Deliverables:**
  - Reliable `QwenClient` and `run_analysis()` orchestration returning `AnalyzeResponse`-compatible data
  - Prompt and parsing logic resilient to vague, messy chat/email/note inputs
- **Integration Dependencies:**
  - Outputs feed directly into **Piyush Singh**'s `evidence_validator.py` and `backend/app/api/routes.py`.
  - Coordinates evaluation test cases and prompt quality feedback with **Nitin Kumar**.

---

### 5. Nitin Kumar — QA, Research and Evaluation
- **Branch Name:** `feat/qa-evaluation`
- **Owned Paths:**
  - `backend/tests/`
- **Responsibilities:**
  - Design test fixtures covering vague, incomplete, contradictory, and well-structured project requests
  - Write unit and integration tests for Pydantic validation (`422`), evidence substring verification, `"To be confirmed"` enforcement, and error handling
  - Evaluate AI output accuracy (evidence fidelity, hallucination rate, question relevance) and report regressions
- **Expected Deliverables:**
  - Automated `pytest` suite covering API contract, edge cases, and mocked Ollama/Qwen responses
  - Evaluation checklist and verification report before phase sign-off
- **Integration Dependencies:**
  - Tests against schemas and services built by **Piyush Singh** and **Rudransh Singh**, and verifies end-to-end flows with **Ashutosh Kumar**.

---

### 6. Jitin Rajput — UI/UX and Documentation
- **Branch Name:** `feat/uiux-docs`
- **Owned Paths:**
  - `docs/`
  - `frontend/src/app/globals.css`
- **Responsibilities:**
  - Define UI/UX wireframes, visual hierarchy, typography, and Tailwind styling tokens for evidence-first readability
  - Maintain `docs/ARCHITECTURE.md`, `docs/API_CONTRACT.md`, `docs/SETUP.md`, and `docs/TEAM_TASKS.md`
  - Ensure all documentation stays consistent with implemented code and API schemas
- **Expected Deliverables:**
  - Clear UI/UX design guidance and base styling tokens in `globals.css`
  - Accurate, up-to-date architecture, setup, and API contract documentation
- **Integration Dependencies:**
  - Collaborates with **Ashutosh Kumar** on component layout/UX and **Piyush Singh** / **Arnav Sachan** on API and architecture docs.

---

## 2. GitHub Collaboration Workflow

### Branching Strategy
- **`main`:** Protected integration branch. Always kept deployable; no direct commits after Phase 0.1.
- **Feature Branches:** Each member works on their assigned branch (or task-specific sub-branches off `main`):
  - `feat/integration-orchestration` (Arnav Sachan)
  - `feat/frontend-ui` (Ashutosh Kumar)
  - `feat/backend-api-validation` (Piyush Singh)
  - `feat/ai-qwen-pipeline` (Rudransh Singh)
  - `feat/qa-evaluation` (Nitin Kumar)
  - `feat/uiux-docs` (Jitin Rajput)

### Pull Request (PR) Workflow
1. Pull latest `main` before starting or rebasing a feature branch.
2. Keep changes within your owned folders whenever possible.
3. Run local checks (`npm run lint` for frontend; `pytest` / syntax checks for backend) before opening a PR.
4. Open a PR targeting `main` with a summary of changes, verification results, and any contract/shared-file notes.
5. Require at least one peer review (and Team Lead sign-off for contract or integration changes) before merging into `main`.

### Commit Message Conventions
Follow **Conventional Commits**:
- `feat: add editable project brief component`
- `fix: normalize whitespace in evidence substring check`
- `docs: clarify 422 validation response in API contract`
- `test: add edge-case fixtures for blank and contradictory requests`
- `chore: update frontend eslint configuration`

### Integration Rules (Avoiding Conflicts)
1. **Contract Changes Require Coordination:** Any change to `backend/app/schemas/analysis.py`, `frontend/src/types/analysis.ts`, or `docs/API_CONTRACT.md` must be agreed upon and updated together in a dedicated PR before workstreams build against it.
2. **Respect Folder Ownership:** Do not refactor another member's owned files inside an unrelated feature PR.
3. **Never Commit Secrets:** Verify `git status` and `git diff` before pushing to ensure no `.env` or `.env.local` files are staged.
