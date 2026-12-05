# BriefReady API Contract (Round 2)

Source of truth: [backend/app/schemas/analysis.py](../backend/app/schemas/analysis.py)  
TypeScript mirror: [frontend/src/types/analysis.ts](../frontend/src/types/analysis.ts)

---

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Health check returning `{"status": "ok"}` |
| `POST` | `/api/analyze` | Run the 7-stage pipeline on raw project text + optional `client_answers` |
| `POST` | `/api/briefs` | Format an edited `ProjectBrief` (and optional questions) for copy/export |

---

## `POST /api/analyze`

### Request

```json
{
  "text": "I need an e-commerce website with online payments.",
  "client_answers": {
    "timeline": "Launch in 6 weeks"
  }
}
```

- `text` (`string`, required): Non-empty after trimming whitespace; maximum **5,000 characters**.
- `client_answers` (`Record<string, string> | null`, optional): Map of `parameter_id` to client answer for re-running analysis and validation.

### Response (`200 OK` — `AnalysisResult`)

- `project_type` (`string | null`)
- `classification_confidence` (`number`, `0.0`–`1.0`)
- `findings` (`Finding[]`):
  - `parameter_id` (`string`)
  - `label` (`string`)
  - `status`: `"Confirmed" | "Unclear" | "Missing" | "Conflict"`
  - `quote`, `quote_start`, `quote_end` (`string | null`, `number | null`)
  - `quote_2`, `quote_2_start`, `quote_2_end` (`string | null`, `number | null`)
  - `reason` (`string`)
  - `priority`: `"Blocker" | "Important" | "Optional"`
  - `applicability`: `"Applicable" | "Not Applicable" | "Undetermined"`
  - `vague_term` (`string | null`)
- `questions` (`Question[]`): `{ parameter_id, text, priority }`
- `brief` (`ProjectBrief`): Includes `draft_notice: "Draft, not agreed"`, `project_type`, and 16 website brief fields defaulting to `"To be confirmed"` (or `["To be confirmed"]` for list fields).
- `warnings` (`string[]`)

---

## `POST /api/briefs`

### Request (`BriefExportRequest`)

```json
{
  "brief": { "draft_notice": "Draft, not agreed", "project_type": "Website", "...": "..." },
  "questions": [],
  "format": "markdown"
}
```

### Response (`200 OK` — `BriefExportResponse`)

```json
{
  "formatted_text": "# Project Brief (Draft, not agreed)\n...",
  "format": "markdown"
}
```

---

## Error Responses

- `422 Unprocessable Entity`: FastAPI/Pydantic validation errors (`detail` array with `type`, `loc`, `msg`, `input`).
- `503 Service Unavailable`: `ErrorResponse` with `AI_SERVICE_UNAVAILABLE` or `MODEL_NOT_FOUND`.
- `502 Bad Gateway`: `ErrorResponse` with `AI_TIMEOUT` or `UPSTREAM_AI_ERROR`.
- `500 Internal Server Error`: `ErrorResponse` with `INTERNAL_ERROR`.
