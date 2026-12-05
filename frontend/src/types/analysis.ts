/**
 * TypeScript types matching the BriefReady POST /api/analyze API contract.
 * Keep in sync with backend/app/schemas/analysis.py and docs/API_CONTRACT.md.
 */

export const TO_BE_CONFIRMED = "To be confirmed" as const;

export interface AnalyzeRequest {
  project_request: string;
}

export interface ConfirmedItem {
  id: string;
  requirement: string;
  evidence: string;
  category?: string | null;
}

export interface UnclearItem {
  id: string;
  item: string;
  reason: string;
  evidence: string;
}

export interface MissingItem {
  id: string;
  item: string;
  impact: string;
}

export type QuestionPriority = "high" | "medium" | "low";

export interface QuestionItem {
  id: string;
  question: string;
  priority: QuestionPriority;
  related_to: string;
}

export type DeliverableStatus = "confirmed" | "to_be_confirmed";

export interface DeliverableItem {
  id: string;
  title: string;
  description: string;
  status: DeliverableStatus;
}

export interface ProjectBrief {
  project_title: string;
  overview: string;
  objectives: string[];
  target_users: string;
  confirmed_scope: string[];
  out_of_scope: string[];
  timeline: string;
  budget: string;
  constraints_and_assumptions: string[];
}

export interface AnalyzeResponse {
  confirmed: ConfirmedItem[];
  unclear: UnclearItem[];
  missing: MissingItem[];
  questions: QuestionItem[];
  deliverables: DeliverableItem[];
  project_brief: ProjectBrief;
}

export interface ApiErrorResponse {
  detail: string;
  error_code?: string;
}
