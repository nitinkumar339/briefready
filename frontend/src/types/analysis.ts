/**
 * TypeScript types matching the Round 2 BriefReady API contract.
 * Keep in sync with backend/app/schemas/analysis.py and docs/API_CONTRACT.md.
 */

export const TO_BE_CONFIRMED = "To be confirmed" as const;
export const DRAFT_NOTICE = "Draft, not agreed" as const;
export const MAX_INPUT_CHARS = 5000;

export type FindingStatus = "Confirmed" | "Unclear" | "Missing" | "Conflict";
export type PriorityLevel = "Blocker" | "Important" | "Optional";
export type ApplicabilityStatus = "Applicable" | "Not Applicable" | "Undetermined";

export interface AnalyzeRequest {
  text: string;
  client_answers?: Record<string, string> | null;
}

export interface Finding {
  parameter_id: string;
  label: string;
  status: FindingStatus;
  quote?: string | null;
  quote_start?: number | null;
  quote_end?: number | null;
  quote_2?: string | null;
  quote_2_start?: number | null;
  quote_2_end?: number | null;
  reason: string;
  priority: PriorityLevel;
  applicability: ApplicabilityStatus;
  vague_term?: string | null;
}

export interface Question {
  parameter_id: string;
  text: string;
  priority: PriorityLevel;
}

export interface ProjectBrief {
  draft_notice: string;
  project_type: string;
  project_objective: string;
  target_audience: string;
  website_type: string;
  pages_and_scope: string[];
  features: string[];
  user_authentication: string;
  payment_gateway: string;
  design_direction: string;
  responsive_requirements: string;
  integrations: string[];
  content_responsibility: string;
  technology_constraints: string;
  hosting_and_deployment: string;
  timeline: string;
  budget: string;
  maintenance: string;
}

export interface AnalysisResult {
  project_type: string | NoneOrString;
  classification_confidence: number;
  findings: Finding[];
  questions: Question[];
  brief: ProjectBrief;
  warnings: string[];
}

type NoneOrString = string | null;

export interface BriefExportRequest {
  brief: ProjectBrief;
  questions?: Question[] | null;
  format: "markdown" | "plain";
}

export interface BriefExportResponse {
  formatted_text: string;
  format: "markdown" | "plain";
}

export interface ApiErrorResponse {
  detail: string;
  error_code?: string;
}
