/**
 * TypeScript types matching the Round 2 BriefReady API contract.
 * Keep in sync with backend/app/schemas/analysis.py and docs/API_CONTRACT.md.
 */

export const TO_BE_CONFIRMED = "To be confirmed" as const;
export const DRAFT_NOTICE = "Draft, not agreed" as const;
export const MAX_INPUT_CHARS = 5000;
export const MAX_CLIENT_ANSWERS = 20;
export const MAX_CLIENT_ANSWER_CHARS = 2000;
export const MAX_TOTAL_CLIENT_ANSWER_CHARS = 10000;

export type FindingStatus = "Confirmed" | "Unclear" | "Missing" | "Conflict";
export type PriorityLevel = "Blocker" | "Important" | "Optional";
export type ApplicabilityStatus = "Applicable" | "Not Applicable" | "Undetermined";
export type EvidenceSource = "original_request" | "client_answer";
export type ResolutionSource =
  | "original_request"
  | "client_answer"
  | "validator"
  | "conflict_rule";
export type ResolutionState = "unresolved" | "resolved" | "reopened";

export interface ClientAnswer {
  answer_id: string;
  parameter_id: string;
  text: string;
}

export interface Evidence {
  source: EvidenceSource;
  source_id: string;
  quote: string;
  quote_start: number;
  quote_end: number;
}

export interface ResolutionEvent {
  previous_status: FindingStatus;
  new_status: FindingStatus;
  source: ResolutionSource;
  source_id: string;
  evidence_index?: number | null;
  explanation: string;
}

export interface ResolutionMetadata {
  state: ResolutionState;
  history: ResolutionEvent[];
}

export interface AnalyzeRequest {
  text: string;
  client_answers?: ClientAnswer[];
  previous_findings?: Finding[];
}

export interface Finding {
  finding_id?: string;
  parameter_id: string;
  label: string;
  status: FindingStatus;
  evidence?: Evidence[];
  resolution?: ResolutionMetadata | null;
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
