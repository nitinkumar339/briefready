# BriefReady API Contract (Task 4)

Source of truth: [backend/app/schemas/analysis.py](../backend/app/schemas/analysis.py)  
TypeScript mirror: [frontend/src/types/analysis.ts](../frontend/src/types/analysis.ts)

---

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Health check returning `{"status": "ok"}` |
| `POST` | `/api/analyze` | Run the 7-stage pipeline on raw project text + optional `client_answers` and `previous_findings` |
| `POST` | `/api/briefs` | Format an edited `ProjectBrief` (and optional questions) for copy/export |

---

## Pipeline Overview

`POST /api/analyze` executes seven sequential stages in fixed order:

1. **Stage 1 — Classifier (LLM):** Classifies `text` (`project_type`, `classification_confidence`).
2. **Stage 2 — Parameter Selector (Rules):** Selects applicable website parameters.
3. **Stage 3 — Extractor (LLM):** Extracts requirement statements separately from `text` and each `ClientAnswer.text`.
4. **Stage 4 — Status Labeler (LLM):** Produces initial `Confirmed`, `Unclear`, or `Missing` drafts per source.
5. **Stage 5 — Validator (Deterministic Python):** Verifies every quote against its exact source text, computes zero-based offsets, enforces vague-term/payment-separation/conflict rules, revalidates `previous_findings`, preserves stable `finding_id`s, tracks `ResolutionMetadata`, and dual-writes legacy `quote*` fields.
6. **Stage 6 — Question Generator (LLM):** Generates prioritized clarification questions from validated `Unclear`, `Missing`, and `Conflict` findings.
7. **Stage 7 — Brief Generator (Deterministic Python):** Assembles `ProjectBrief` strictly from validated `Confirmed` findings (leaving unresolved fields as `"To be confirmed"`).

---

## `POST /api/analyze`

### Request (`AnalyzeRequest`)

- `text` (`string`, required): Original client project request. Stripped of leading/trailing whitespace; must be non-empty (`min_length=1`, maximum `settings.max_input_chars`, default **5,000** characters counting all raw characters). Evaluated independently from `client_answers`.
- `client_answers` (`ClientAnswer[]`, optional, default `[]`): Structured clarification answers for re-analysis (maximum `settings.max_client_answers` = **20** items; maximum `settings.max_total_client_answer_chars` = **10,000** combined characters).
  - Each `ClientAnswer` is evaluated against its own exact `text` (never concatenated onto `text`).
  - Multiple `ClientAnswer` entries for the same `parameter_id` are supported.
  - Every `answer_id` within `client_answers` must be unique (duplicates return `422`).
- `previous_findings` (`Finding[]`, optional, default `[]`): Findings returned by an earlier `POST /api/analyze` pass.

> **Stateless Re-analysis Responsibility:** `POST /api/analyze` does not persist prior passes or clarification texts. Whenever `previous_findings` is supplied, the caller **must** supply the **accumulated** `client_answers` list (including historical answers referenced by `previous_findings`) so the validator can revalidate every prior evidence item against its exact original source text. Unverifiable or missing historical evidence is dropped with a warning.

### `ClientAnswer` Schema

| Field | Type | Constraints |
| --- | --- | --- |
| `answer_id` | `string` | Required, `min_length=1`, stripped, must not be blank/whitespace-only, unique within `client_answers`. |
| `parameter_id` | `string` | Required, `min_length=1`, stripped, must not be blank/whitespace-only. |
| `text` | `string` | Required, `min_length=1`, maximum `settings.max_client_answer_chars` (**2,000** characters counting raw characters), stripped, must not be blank/whitespace-only. |

### `Evidence` Schema

| Field | Type | Description / Constraints |
| --- | --- | --- |
| `source` | `"original_request" \| "client_answer"` | Identifies which input text the quote came from. |
| `source_id` | `string` | `"original_request"` when `source` is `"original_request"`, or the exact `ClientAnswer.answer_id` when `source` is `"client_answer"` (`min_length=1`). |
| `quote` | `string` | Verbatim matched substring (`min_length=1`). |
| `quote_start` | `number` | Zero-based start index (`>= 0`) within the exact source text (`text` or `ClientAnswer.text`), never concatenated text. |
| `quote_end` | `number` | Zero-based end-exclusive index (`> 0`, `quote_end > quote_start`, and `quote_end - quote_start == len(quote)`). |

### `ResolutionMetadata` & `ResolutionEvent` Schemas

- `ResolutionMetadata`:
  - `state`: `"unresolved" | "resolved" | "reopened"`
  - `history`: `ResolutionEvent[]` (preserved from `previous_findings` and appended whenever `status` transitions)
- `ResolutionEvent`:
  - `previous_status`: `"Confirmed" | "Unclear" | "Missing" | "Conflict"`
  - `new_status`: `"Confirmed" | "Unclear" | "Missing" | "Conflict"`
  - `source`: `"original_request" | "client_answer" | "validator" | "conflict_rule"`
  - `source_id`: `string` (`"original_request"`, `ClientAnswer.answer_id`, `"validator"`, or conflict rule ID; `min_length=1`)
  - `evidence_index`: `number | null` (`>= 0`, index into `Finding.evidence` when verified evidence caused the transition; `null` for system-generated transitions)
  - `explanation`: `string`

**Resolution Rules:**
- **Verified evidence required:** A finding is marked `state: "resolved"` only when transitioning from `"Missing"`, `"Unclear"`, or `"Conflict"` to `"Confirmed"` with at least one verified `Evidence` entry. Vague, insufficient, or unverified answers do not resolve findings.
- **Clarifying `Unclear` findings:** A verified, non-vague `"Confirmed"` `client_answer` clarification supersedes an `"Unclear"` finding from `"original_request"` while retaining both verified items in `evidence[]`.
- **Reopening:** If a previously `"Confirmed"` finding transitions to `"Missing"`, `"Unclear"`, or `"Conflict"` (e.g., missing historical `ClientAnswer`, unverifiable/ambiguous legacy quote, or newly detected conflict), `state` becomes `"reopened"`.
- **System-generated transitions:** Validator downgrades/rejections and deterministic conflict rules record `source: "validator"` (`source_id: "validator"`) or `source: "conflict_rule"` (`source_id: <rule_id>`) with `evidence_index: null`.

### Response (`200 OK` — `AnalysisResult`)

- `project_type` (`string | null`)
- `classification_confidence` (`number`, `0.0`–`1.0`)
- `findings` (`Finding[]`):
  - `finding_id` (`string`, deterministic ID such as `"finding:<parameter_id>"` or `"conflict:<rule_id>"`, preserved across re-analysis; defaults to `""` on unvalidated drafts)
  - `parameter_id` (`string`)
  - `label` (`string`)
  - `status`: `"Confirmed" | "Unclear" | "Missing" | "Conflict"`
  - `evidence` (`Evidence[]`, canonical structured evidence representation; default `[]`)
  - `resolution` (`ResolutionMetadata | null`, default `null`)
  - `quote`, `quote_start`, `quote_end` (`string | null`, `number | null`): Legacy flat fields temporarily dual-written from `evidence[0]` for downstream compatibility
  - `quote_2`, `quote_2_start`, `quote_2_end` (`string | null`, `number | null`): Legacy flat fields temporarily dual-written from `evidence[1]` for downstream compatibility
  - `reason` (`string`)
  - `priority`: `"Blocker" | "Important" | "Optional"`
  - `applicability`: `"Applicable" | "Not Applicable" | "Undetermined"`
  - `vague_term` (`string | null`, default `null`)
- `questions` (`Question[]`): `{ parameter_id, text, priority }`
- `brief` (`ProjectBrief`): Includes `draft_notice: "Draft, not agreed"`, `project_type`, and 16 website brief fields defaulting to `"To be confirmed"` (or `["To be confirmed"]` for list fields).
- `warnings` (`string[]`)

---

## Re-analysis Workflow Example

### 1. Initial Analysis Request

```json
{
  "text": "I need an e-commerce website with online payments.",
  "client_answers": [],
  "previous_findings": []
}
```

### 2. Initial Analysis Response (`200 OK`, Excerpt)

```json
{
  "project_type": "Website",
  "classification_confidence": 0.92,
  "findings": [
    {
      "finding_id": "finding:website_type",
      "parameter_id": "website_type",
      "label": "Website Type",
      "status": "Confirmed",
      "evidence": [
        {
          "source": "original_request",
          "source_id": "original_request",
          "quote": "e-commerce website",
          "quote_start": 10,
          "quote_end": 28
        }
      ],
      "resolution": null,
      "quote": "e-commerce website",
      "quote_start": 10,
      "quote_end": 28,
      "quote_2": null,
      "quote_2_start": null,
      "quote_2_end": null,
      "reason": "Explicitly requested.",
      "priority": "Blocker",
      "applicability": "Applicable",
      "vague_term": null
    },
    {
      "finding_id": "finding:payment_gateway",
      "parameter_id": "payment_gateway",
      "label": "Payment Gateway",
      "status": "Unclear",
      "evidence": [
        {
          "source": "original_request",
          "source_id": "original_request",
          "quote": "online payments",
          "quote_start": 34,
          "quote_end": 49
        }
      ],
      "resolution": null,
      "quote": "online payments",
      "quote_start": 34,
      "quote_end": 49,
      "quote_2": null,
      "quote_2_start": null,
      "quote_2_end": null,
      "reason": "Payment provider not specified.",
      "priority": "Important",
      "applicability": "Applicable",
      "vague_term": null
    },
    {
      "finding_id": "finding:timeline",
      "parameter_id": "timeline",
      "label": "Timeline",
      "status": "Missing",
      "evidence": [],
      "resolution": null,
      "quote": null,
      "quote_start": null,
      "quote_end": null,
      "quote_2": null,
      "quote_2_start": null,
      "quote_2_end": null,
      "reason": "Timeline was not specified in the project request.",
      "priority": "Blocker",
      "applicability": "Applicable",
      "vague_term": null
    }
  ],
  "questions": [
    {
      "parameter_id": "timeline",
      "text": "What is your target launch date?",
      "priority": "Blocker"
    },
    {
      "parameter_id": "payment_gateway",
      "text": "Which payment gateway do you prefer?",
      "priority": "Important"
    }
  ],
  "brief": {
    "draft_notice": "Draft, not agreed",
    "project_type": "Website",
    "website_type": "e-commerce website",
    "payment_gateway": "To be confirmed",
    "timeline": "To be confirmed"
  },
  "warnings": []
}
```

### 3. Re-analysis Request (with Accumulated `client_answers` & `previous_findings`)

```json
{
  "text": "I need an e-commerce website with online payments.",
  "client_answers": [
    {
      "answer_id": "ans_tl_1",
      "parameter_id": "timeline",
      "text": "Target: Launch in 6 weeks."
    },
    {
      "answer_id": "ans_pay_1",
      "parameter_id": "payment_gateway",
      "text": "Use Stripe for customer checkout."
    }
  ],
  "previous_findings": [
    {
      "finding_id": "finding:website_type",
      "parameter_id": "website_type",
      "label": "Website Type",
      "status": "Confirmed",
      "evidence": [
        {
          "source": "original_request",
          "source_id": "original_request",
          "quote": "e-commerce website",
          "quote_start": 10,
          "quote_end": 28
        }
      ],
      "resolution": null,
      "quote": "e-commerce website",
      "quote_start": 10,
      "quote_end": 28,
      "reason": "Explicitly requested.",
      "priority": "Blocker",
      "applicability": "Applicable"
    },
    {
      "finding_id": "finding:payment_gateway",
      "parameter_id": "payment_gateway",
      "label": "Payment Gateway",
      "status": "Unclear",
      "evidence": [
        {
          "source": "original_request",
          "source_id": "original_request",
          "quote": "online payments",
          "quote_start": 34,
          "quote_end": 49
        }
      ],
      "resolution": null,
      "quote": "online payments",
      "quote_start": 34,
      "quote_end": 49,
      "reason": "Payment provider not specified.",
      "priority": "Important",
      "applicability": "Applicable"
    },
    {
      "finding_id": "finding:timeline",
      "parameter_id": "timeline",
      "label": "Timeline",
      "status": "Missing",
      "evidence": [],
      "resolution": null,
      "reason": "Timeline was not specified in the project request.",
      "priority": "Blocker",
      "applicability": "Applicable"
    }
  ]
}
```

### 4. Re-analysis Response (`200 OK`, Excerpt)

```json
{
  "project_type": "Website",
  "classification_confidence": 0.92,
  "findings": [
    {
      "finding_id": "finding:payment_gateway",
      "parameter_id": "payment_gateway",
      "label": "Payment Gateway",
      "status": "Confirmed",
      "evidence": [
        {
          "source": "client_answer",
          "source_id": "ans_pay_1",
          "quote": "Stripe",
          "quote_start": 4,
          "quote_end": 10
        },
        {
          "source": "original_request",
          "source_id": "original_request",
          "quote": "online payments",
          "quote_start": 34,
          "quote_end": 49
        }
      ],
      "resolution": {
        "state": "resolved",
        "history": [
          {
            "previous_status": "Unclear",
            "new_status": "Confirmed",
            "source": "client_answer",
            "source_id": "ans_pay_1",
            "evidence_index": 0,
            "explanation": "Resolved via verified client_answer evidence 'ans_pay_1'."
          }
        ]
      },
      "quote": "Stripe",
      "quote_start": 4,
      "quote_end": 10,
      "quote_2": "online payments",
      "quote_2_start": 34,
      "quote_2_end": 49,
      "reason": "Payment provider not specified. Confirmed via client clarification.",
      "priority": "Important",
      "applicability": "Applicable",
      "vague_term": null
    },
    {
      "finding_id": "finding:timeline",
      "parameter_id": "timeline",
      "label": "Timeline",
      "status": "Confirmed",
      "evidence": [
        {
          "source": "client_answer",
          "source_id": "ans_tl_1",
          "quote": "Launch in 6 weeks",
          "quote_start": 8,
          "quote_end": 25
        }
      ],
      "resolution": {
        "state": "resolved",
        "history": [
          {
            "previous_status": "Missing",
            "new_status": "Confirmed",
            "source": "client_answer",
            "source_id": "ans_tl_1",
            "evidence_index": 0,
            "explanation": "Resolved via verified client_answer evidence 'ans_tl_1'."
          }
        ]
      },
      "quote": "Launch in 6 weeks",
      "quote_start": 8,
      "quote_end": 25,
      "quote_2": null,
      "quote_2_start": null,
      "quote_2_end": null,
      "reason": "Confirmed via client clarification.",
      "priority": "Blocker",
      "applicability": "Applicable",
      "vague_term": null
    }
  ],
  "questions": [],
  "brief": {
    "draft_notice": "Draft, not agreed",
    "project_type": "Website",
    "payment_gateway": "Stripe; online payments",
    "timeline": "Launch in 6 weeks"
  },
  "warnings": []
}
```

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

## Error Responses & Warnings

- `warnings` (`string[]` on `AnalysisResult`): Deduplicated pipeline/validation warnings (e.g., unsupported scope, stage retry fallbacks, rejected quotes, ambiguous legacy quotes, or missing historical `ClientAnswer` IDs).
- `422 Unprocessable Entity`: FastAPI/Pydantic validation errors (`detail` array with `type`, `loc`, `msg`, `input`)—including blank or >5,000-char `text`, blank `ClientAnswer` fields, duplicate `answer_id`, or invalid `Evidence` offsets.
- `503 Service Unavailable`: `ErrorResponse` (`{ "detail": "...", "error_code": "..." }`) with `AI_SERVICE_UNAVAILABLE` or `MODEL_NOT_FOUND`.
- `502 Bad Gateway`: `ErrorResponse` with `AI_TIMEOUT` or `UPSTREAM_AI_ERROR`.
- `500 Internal Server Error`: `ErrorResponse` with `INTERNAL_ERROR`.
