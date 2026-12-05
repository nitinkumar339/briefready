# BriefReady API Contract

This document defines the HTTP contract between the Next.js frontend and the FastAPI backend.
The Pydantic source of truth is [backend/app/schemas/analysis.py](../backend/app/schemas/analysis.py) and the TypeScript mirror is [frontend/src/types/analysis.ts](../frontend/src/types/analysis.ts).

---

## Endpoints Overview

| Method | Path | Purpose | Status |
| --- | --- | --- | --- |
| `GET` | `/health` | Service health check (local & deployment) | Active (`{"status": "ok"}`) |
| `POST` | `/api/analyze` | Analyze raw project request into structured brief | Active (Qwen 3 8B via Ollama) |

---

## `POST /api/analyze`

Analyzes a raw client project request and returns classified requirements, client questions, deliverables, and an editable project brief.

### Request

**Headers**
- `Content-Type: application/json`

**Body**
```json
{
  "project_request": "Raw project request text"
}
```

| Field | Type | Required | Constraints |
| --- | --- | --- | --- |
| `project_request` | `string` | Yes | Non-empty after trimming whitespace; max 20,000 characters. |

---

### Success Response (`200 OK`)

**Top-level fields**

| Field | Type | Description |
| --- | --- | --- |
| `confirmed` | `ConfirmedItem[]` | Requirements explicitly stated in `project_request`, each with exact `evidence`. |
| `unclear` | `UnclearItem[]` | Ambiguous or underspecified statements, each with exact `evidence`. |
| `missing` | `MissingItem[]` | Essential details absent from the request. **Never contains fabricated evidence.** |
| `questions` | `QuestionItem[]` | Prioritized clarification questions to send to the client. |
| `deliverables` | `DeliverableItem[]` | Checklist of deliverables derived from the request. |
| `project_brief` | `ProjectBrief` | Structured brief built from confirmed info only; unresolved fields use `"To be confirmed"`. |

#### Nested Object Schemas

**`ConfirmedItem`**
- `id` (`string`, required): Unique ID (e.g., `"conf-1"`).
- `requirement` (`string`, required): Clear statement of the confirmed requirement.
- `evidence` (`string`, required, non-empty): Exact quote or phrase from `project_request`.
- `category` (`string | null`, optional): Category tag (e.g., `"scope"`, `"platform"`, `"timeline"`).

**`UnclearItem`**
- `id` (`string`, required): Unique ID (e.g., `"unc-1"`).
- `item` (`string`, required): Summary of the ambiguous statement.
- `reason` (`string`, required): Why clarification is needed.
- `evidence` (`string`, required, non-empty): Exact quote or phrase from `project_request`.

**`MissingItem`**
- `id` (`string`, required): Unique ID (e.g., `"miss-1"`).
- `item` (`string`, required): Name of the missing project detail.
- `impact` (`string`, required): Why this gap matters before work begins.

**`QuestionItem`**
- `id` (`string`, required): Unique ID (e.g., `"q-1"`).
- `question` (`string`, required): Actionable question for the client.
- `priority` (`"high" | "medium" | "low"`, required): Risk-based priority.
- `related_to` (`string`, required): ID or topic of the `unclear` or `missing` item.

**`DeliverableItem`**
- `id` (`string`, required): Unique ID (e.g., `"del-1"`).
- `title` (`string`, required): Short deliverable name.
- `description` (`string`, required): Concrete description of the deliverable.
- `status` (`"confirmed" | "to_be_confirmed"`, required): Confirmation status.

**`ProjectBrief`**
- `project_title` (`string`, required): Confirmed title or `"To be confirmed"`.
- `overview` (`string`, required): Confirmed summary or `"To be confirmed"`.
- `objectives` (`string[]`, required): Confirmed objectives, or `["To be confirmed"]`.
- `target_users` (`string`, required): Confirmed audience or `"To be confirmed"`.
- `confirmed_scope` (`string[]`, required): Confirmed scope items, or `["To be confirmed"]`.
- `out_of_scope` (`string[]`, required): Confirmed exclusions, or `["To be confirmed"]`.
- `timeline` (`string`, required): Confirmed timeline or `"To be confirmed"`.
- `budget` (`string`, required): Confirmed budget or `"To be confirmed"`.
- `constraints_and_assumptions` (`string[]`, required): Confirmed constraints, or `["To be confirmed"]`.

#### Example Success Response

```json
{
  "confirmed": [
    {
      "id": "conf-1",
      "requirement": "Build a marketing website for a local bakery.",
      "evidence": "we need a marketing website for our bakery",
      "category": "scope"
    },
    {
      "id": "conf-2",
      "requirement": "Include an online menu page.",
      "evidence": "must show our daily pastry menu",
      "category": "feature"
    }
  ],
  "unclear": [
    {
      "id": "unc-1",
      "item": "Online ordering capability",
      "reason": "The request mentions letting customers 'maybe order ahead' without confirming checkout or payment needs.",
      "evidence": "maybe let people order ahead for pickup"
    }
  ],
  "missing": [
    {
      "id": "miss-1",
      "item": "Target launch date",
      "impact": "Cannot estimate sprint schedule or resource availability without a deadline."
    },
    {
      "id": "miss-2",
      "item": "Project budget",
      "impact": "Determines whether custom design or a template-based approach is feasible."
    }
  ],
  "questions": [
    {
      "id": "q-1",
      "question": "Do you need online payment and pickup ordering in v1, or only an informational menu?",
      "priority": "high",
      "related_to": "unc-1"
    },
    {
      "id": "q-2",
      "question": "What is your target launch date and budget range for this project?",
      "priority": "high",
      "related_to": "miss-1"
    }
  ],
  "deliverables": [
    {
      "id": "del-1",
      "title": "Responsive Marketing Website",
      "description": "Public-facing website featuring bakery overview and daily pastry menu.",
      "status": "confirmed"
    },
    {
      "id": "del-2",
      "title": "Pickup Pre-Order Flow",
      "description": "Order-ahead functionality pending client confirmation on scope and payments.",
      "status": "to_be_confirmed"
    }
  ],
  "project_brief": {
    "project_title": "Bakery Marketing Website",
    "overview": "A marketing website for a local bakery featuring its daily pastry menu.",
    "objectives": [
      "Showcase the bakery and its daily pastry menu online"
    ],
    "target_users": "To be confirmed",
    "confirmed_scope": [
      "Marketing website",
      "Daily pastry menu display"
    ],
    "out_of_scope": [
      "To be confirmed"
    ],
    "timeline": "To be confirmed",
    "budget": "To be confirmed",
    "constraints_and_assumptions": [
      "To be confirmed"
    ]
  }
}
```

---

### Error Responses

#### Validation Errors (`422 Unprocessable Entity`)

FastAPI and Pydantic v2 automatically validate incoming JSON against `AnalyzeRequest` and return a `detail` array (not `ErrorResponse`) when a field is missing, empty, whitespace-only, or exceeds 20,000 characters.

- **Whitespace-only `project_request` (e.g., `{"project_request": "   "}`):**
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": ["body", "project_request"],
      "msg": "Value error, project_request must not be empty or whitespace only.",
      "input": "   ",
      "ctx": {
        "error": {}
      }
    }
  ]
}
```
- **Empty string `project_request` (`""`):** triggers Pydantic's `min_length=1` constraint with `"type": "string_too_short"`.
- **Missing `project_request` field:** triggers `"type": "missing"`.

#### Application & Upstream Errors

Application errors (`400`, `502`, `500`) follow `ErrorResponse`:

```json
{
  "detail": "Human-readable error message",
  "error_code": "MACHINE_READABLE_CODE"
}
```

| Status | Cause | Example Response |
| --- | --- | --- |
| `400 Bad Request` | Business-rule input error | `{"detail": "Request text is too short to analyze.", "error_code": "INVALID_INPUT"}` |
| `503 Service Unavailable` | Local Ollama unavailable or `qwen3:8b` model not installed | `{"detail": "Local Ollama service is unavailable. Ensure Ollama is running.", "error_code": "AI_SERVICE_UNAVAILABLE"}` |
| `502 Bad Gateway` | Upstream AI failure or unvalidated AI output | `{"detail": "AI analysis service returned an invalid response.", "error_code": "UPSTREAM_AI_ERROR"}` |
| `500 Internal Server Error` | Unhandled backend exception | `{"detail": "An unexpected error occurred.", "error_code": "INTERNAL_ERROR"}` |
