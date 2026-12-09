import { parseLineList } from "@/lib/briefListUtils";
import {
  MAX_CLIENT_ANSWERS,
  MAX_CLIENT_ANSWER_CHARS,
  MAX_TOTAL_CLIENT_ANSWER_CHARS,
  TO_BE_CONFIRMED,
  type AnalysisResult,
  type ClientAnswer,
  type Finding,
  type PriorityLevel,
  type ProjectBrief,
  type Question,
} from "@/types/analysis";

export type ManagedAnswerStatus = "active" | "retracted" | "superseded";

export interface ManagedClientAnswer extends ClientAnswer {
  status: ManagedAnswerStatus;
  superseded_by?: string | null;
}

/**
 * Multi-value list parameters allow additive client answers across passes.
 * All other parameters are scalar: a new answer supersedes earlier answers
 * for that parameter in outgoing API payloads.
 */
export const ADDITIVE_ANSWER_PARAMETERS: ReadonlySet<string> = new Set([
  "pages_and_scope",
  "features",
  "integrations",
]);

const LIST_BRIEF_FIELDS = new Set<
  "pages_and_scope" | "features" | "integrations"
>(["pages_and_scope", "features", "integrations"]);

const STRING_BRIEF_FIELDS = new Set<
  | "project_objective"
  | "target_audience"
  | "website_type"
  | "user_authentication"
  | "payment_gateway"
  | "design_direction"
  | "responsive_requirements"
  | "content_responsibility"
  | "technology_constraints"
  | "hosting_and_deployment"
  | "timeline"
  | "budget"
  | "maintenance"
>([
  "project_objective",
  "target_audience",
  "website_type",
  "user_authentication",
  "payment_gateway",
  "design_direction",
  "responsive_requirements",
  "content_responsibility",
  "technology_constraints",
  "hosting_and_deployment",
  "timeline",
  "budget",
  "maintenance",
]);

const PRIORITY_ORDER: Record<PriorityLevel, number> = {
  Blocker: 0,
  Important: 1,
  Optional: 2,
};

export interface BuildSubmissionSuccess {
  ok: true;
  nextManagedAnswers: ManagedClientAnswer[];
  payloadAnswers: ClientAnswer[];
  nextSeq: number;
  consumedDraftParams: string[];
}

export interface BuildSubmissionError {
  ok: false;
  error: string;
}

export type BuildSubmissionResult =
  | BuildSubmissionSuccess
  | BuildSubmissionError;

/** Mark a submitted answer as explicitly retracted in frontend history. */
export function retractClientAnswer(
  managedAnswers: readonly ManagedClientAnswer[],
  answerId: string
): ManagedClientAnswer[] {
  return managedAnswers.map((ans) =>
    ans.answer_id === answerId ? { ...ans, status: "retracted" } : ans
  );
}

/** Return active ClientAnswer records matching the backend API schema. */
export function getActiveClientAnswers(
  managedAnswers: readonly ManagedClientAnswer[]
): ClientAnswer[] {
  return managedAnswers
    .filter((ans) => ans.status === "active")
    .map(({ answer_id, parameter_id, text }) => ({
      answer_id,
      parameter_id,
      text,
    }));
}

/**
 * Merge preserved committed answers with non-blank draft inputs into an API payload:
 * - Blank/whitespace-only drafts never retract or delete committed answers.
 * - Scalar parameters supersede prior active answers for that parameter.
 * - Additive list parameters keep multiple distinct active answers.
 * - Validates raw draft lengths and API count/total-character caps.
 */
export function buildClientAnswerSubmission(params: {
  managedAnswers: readonly ManagedClientAnswer[];
  draftAnswers: Readonly<Record<string, string>>;
  nextSeq: number;
}): BuildSubmissionResult {
  let seq = params.nextSeq;
  let working: ManagedClientAnswer[] = params.managedAnswers.map((a) => ({
    ...a,
  }));
  const consumedDraftParams: string[] = [];

  for (const [paramId, rawValue] of Object.entries(params.draftAnswers)) {
    const trimmed = rawValue.trim();
    if (!trimmed) {
      // Blank draft inputs must never erase previously submitted active answers
      continue;
    }

    if (rawValue.length > MAX_CLIENT_ANSWER_CHARS) {
      return {
        ok: false,
        error: `Answer for "${paramId}" exceeds ${MAX_CLIENT_ANSWER_CHARS} characters.`,
      };
    }

    consumedDraftParams.push(paramId);

    const existingActiveSameText = working.find(
      (ans) =>
        ans.status === "active" &&
        ans.parameter_id === paramId &&
        ans.text === trimmed
    );
    if (existingActiveSameText) {
      continue;
    }

    seq += 1;
    const nextAnswerId = `ans_${paramId}_${seq}`;
    const isAdditive = ADDITIVE_ANSWER_PARAMETERS.has(paramId);

    if (!isAdditive) {
      working = working.map((ans) =>
        ans.status === "active" && ans.parameter_id === paramId
          ? { ...ans, status: "superseded", superseded_by: nextAnswerId }
          : ans
      );
    }

    working.push({
      answer_id: nextAnswerId,
      parameter_id: paramId,
      text: trimmed,
      status: "active",
      superseded_by: null,
    });
  }

  const payloadAnswers = getActiveClientAnswers(working);
  if (payloadAnswers.length > MAX_CLIENT_ANSWERS) {
    return {
      ok: false,
      error: `At most ${MAX_CLIENT_ANSWERS} active client answers can be submitted.`,
    };
  }

  const totalChars = payloadAnswers.reduce((sum, ans) => sum + ans.text.length, 0);
  if (totalChars > MAX_TOTAL_CLIENT_ANSWER_CHARS) {
    return {
      ok: false,
      error: `Combined client answers exceed ${MAX_TOTAL_CLIENT_ANSWER_CHARS} characters.`,
    };
  }

  return {
    ok: true,
    nextManagedAnswers: working,
    payloadAnswers,
    nextSeq: seq,
    consumedDraftParams,
  };
}

function extractConfirmedQuotesForFinding(finding: Finding): string[] {
  const resolvedViaClient = Boolean(
    finding.resolution?.history?.some(
      (ev) => ev.new_status === "Confirmed" && ev.source === "client_answer"
    )
  );
  if (resolvedViaClient && finding.evidence && finding.evidence.length > 0) {
    const clientQuotes = finding.evidence
      .filter((ev) => ev.source === "client_answer" && ev.quote.trim())
      .map((ev) => ev.quote.trim());
    if (clientQuotes.length > 0) {
      return clientQuotes;
    }
  }

  if (finding.evidence && finding.evidence.length > 0) {
    const evQuotes = finding.evidence
      .map((ev) => ev.quote.trim())
      .filter(Boolean);
    if (evQuotes.length > 0) {
      return evQuotes;
    }
  }

  const quotes: string[] = [];
  if (finding.quote && finding.quote.trim()) {
    quotes.push(finding.quote.trim());
  }
  if (finding.quote_2 && finding.quote_2.trim()) {
    quotes.push(finding.quote_2.trim());
  }
  return quotes;
}

function buildSynthesizedQuestion(finding: Finding): Question {
  if (finding.status === "Conflict") {
    const q1 =
      finding.evidence?.[0]?.quote?.trim() ||
      finding.quote?.trim() ||
      "one requirement";
    const q2 =
      finding.evidence?.[1]?.quote?.trim() ||
      finding.quote_2?.trim() ||
      "another requirement";
    return {
      parameter_id: finding.parameter_id,
      text: `There appears to be a conflict regarding ${finding.label} ('${q1}' vs '${q2}'). Which requirement should apply?`,
      priority: finding.priority,
    };
  }
  if (finding.vague_term && finding.vague_term.trim()) {
    return {
      parameter_id: finding.parameter_id,
      text: `You mentioned "${finding.vague_term.trim()}" for ${finding.label}. Can you provide specific criteria or examples?`,
      priority: finding.priority,
    };
  }
  return {
    parameter_id: finding.parameter_id,
    text: `Could you clarify the requirements for ${finding.label}?`,
    priority: finding.priority,
  };
}

/**
 * Synchronize `brief` and `questions` atomically after `findings` are manually
 * edited, dismissed, or updated via evidence retraction in workspace UI state.
 */
export function synchronizeWorkspaceResult(
  currentResult: AnalysisResult,
  nextFindings: Finding[],
  affectedParameterIds?: readonly string[],
  manualBriefOverrides?: Readonly<Record<string, string | readonly string[]>>
): AnalysisResult {
  const affectedSet = new Set<string>(affectedParameterIds ?? []);
  if (affectedSet.size === 0) {
    for (const f of currentResult.findings) {
      affectedSet.add(f.parameter_id);
    }
    for (const f of nextFindings) {
      affectedSet.add(f.parameter_id);
    }
  }

  const confirmedByParam = new Map<string, string[]>();
  const confirmedApplicableParams = new Set<string>();
  for (const finding of nextFindings) {
    if (
      finding.status !== "Confirmed" ||
      finding.applicability !== "Applicable"
    ) {
      continue;
    }
    confirmedApplicableParams.add(finding.parameter_id);
    const quotes = extractConfirmedQuotesForFinding(finding);
    if (quotes.length === 0) {
      continue;
    }
    const prevList = confirmedByParam.get(finding.parameter_id) ?? [];
    confirmedByParam.set(finding.parameter_id, [...prevList, ...quotes]);
  }

  const nextBrief: ProjectBrief = { ...currentResult.brief };
  for (const paramId of affectedSet) {
    const values = Array.from(new Set(confirmedByParam.get(paramId) ?? []));
    const manualOverride = manualBriefOverrides?.[paramId];
    const isConfirmedApplicable = confirmedApplicableParams.has(paramId);

    if (LIST_BRIEF_FIELDS.has(paramId as "pages_and_scope" | "features" | "integrations")) {
      const key = paramId as "pages_and_scope" | "features" | "integrations";
      if (values.length > 0) {
        nextBrief[key] = values;
      } else if (isConfirmedApplicable && manualOverride !== undefined) {
        const parsed =
          typeof manualOverride === "string"
            ? parseLineList(manualOverride)
            : manualOverride.map((v) => v.trim()).filter(Boolean);
        nextBrief[key] = parsed.length > 0 ? parsed : [TO_BE_CONFIRMED];
      } else {
        nextBrief[key] = [TO_BE_CONFIRMED];
      }
    } else if (STRING_BRIEF_FIELDS.has(paramId as never)) {
      const key = paramId as keyof Omit<
        ProjectBrief,
        "draft_notice" | "project_type" | "pages_and_scope" | "features" | "integrations"
      >;
      if (values.length > 0) {
        nextBrief[key] = values.join("; ");
      } else if (isConfirmedApplicable && manualOverride !== undefined) {
        const normalized = Array.isArray(manualOverride)
          ? manualOverride.map((v) => v.trim()).filter(Boolean).join("; ")
          : String(manualOverride).trim();
        nextBrief[key] = normalized || TO_BE_CONFIRMED;
      } else {
        nextBrief[key] = TO_BE_CONFIRMED;
      }
    }
  }

  const confirmedParams = new Set<string>(
    nextFindings
      .filter(
        (f) => f.status === "Confirmed" && f.applicability !== "Not Applicable"
      )
      .map((f) => f.parameter_id)
  );

  const unresolvedGaps = nextFindings.filter(
    (f) =>
      (f.status === "Unclear" ||
        f.status === "Missing" ||
        f.status === "Conflict") &&
      f.applicability !== "Not Applicable" &&
      (f.status === "Conflict" || !confirmedParams.has(f.parameter_id))
  );

  const activeGapByParam = new Map<string, Finding[]>();
  for (const gap of unresolvedGaps) {
    const list = activeGapByParam.get(gap.parameter_id) ?? [];
    list.push(gap);
    activeGapByParam.set(gap.parameter_id, list);
  }

  const nextQuestions: Question[] = [];
  const coveredConflictParams = new Set<string>();
  const coveredNonConflictParams = new Set<string>();

  for (const existingQ of currentResult.questions) {
    const gaps = activeGapByParam.get(existingQ.parameter_id);
    if (!gaps || gaps.length === 0) {
      continue;
    }
    const hasConflict = gaps.some((g) => g.status === "Conflict");
    if (hasConflict) {
      // If parameter transitioned into Conflict via an edit, rebuild conflict question below
      if (!affectedSet.has(existingQ.parameter_id) || existingQ.text.includes("conflict")) {
        coveredConflictParams.add(existingQ.parameter_id);
        nextQuestions.push(existingQ);
      }
      continue;
    }
    if (coveredNonConflictParams.has(existingQ.parameter_id)) {
      continue;
    }
    coveredNonConflictParams.add(existingQ.parameter_id);
    const highestPrio = gaps.reduce<PriorityLevel>(
      (best, g) =>
        PRIORITY_ORDER[g.priority] < PRIORITY_ORDER[best] ? g.priority : best,
      gaps[0].priority
    );
    nextQuestions.push({ ...existingQ, priority: highestPrio });
  }

  for (const [paramId, gaps] of activeGapByParam.entries()) {
    const conflictGaps = gaps.filter((g) => g.status === "Conflict");
    if (conflictGaps.length > 0) {
      if (!coveredConflictParams.has(paramId)) {
        for (const c of conflictGaps) {
          nextQuestions.push(buildSynthesizedQuestion(c));
        }
        coveredConflictParams.add(paramId);
      }
      continue;
    }
    if (!coveredNonConflictParams.has(paramId)) {
      nextQuestions.push(buildSynthesizedQuestion(gaps[0]));
      coveredNonConflictParams.add(paramId);
    }
  }

  nextQuestions.sort(
    (a, b) => PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority]
  );

  return {
    ...currentResult,
    findings: nextFindings,
    brief: nextBrief,
    questions: nextQuestions,
  };
}

/**
 * Remove only `client_answer` evidence matching `answerId` from `currentResult.findings`,
 * downgrade findings that no longer have supporting evidence, and resynchronize Brief & Questions.
 */
export function retractEvidenceFromResult(
  currentResult: AnalysisResult,
  answerId: string,
  manualBriefOverrides?: Readonly<Record<string, string | readonly string[]>>
): AnalysisResult {
  const affectedParams = new Set<string>();

  const nextFindings = currentResult.findings.map((finding) => {
    const existingEvidence = finding.evidence ?? [];
    const hadRetracted = existingEvidence.some(
      (ev) => ev.source === "client_answer" && ev.source_id === answerId
    );
    if (!hadRetracted) {
      return finding;
    }

    affectedParams.add(finding.parameter_id);
    const remainingEvidence = existingEvidence.filter(
      (ev) => !(ev.source === "client_answer" && ev.source_id === answerId)
    );
    const firstEv = remainingEvidence[0];
    const secondEv = remainingEvidence[1];
    const hasRemainingClientEv = remainingEvidence.some(
      (ev) => ev.source === "client_answer"
    );

    let nextStatus = finding.status;
    if (finding.status === "Confirmed") {
      const wasResolvedByRetracted = Boolean(
        finding.resolution?.history?.some(
          (ev) =>
            ev.new_status === "Confirmed" &&
            ev.source === "client_answer" &&
            ev.source_id === answerId
        )
      );
      if (remainingEvidence.length === 0) {
        nextStatus = "Missing";
      } else if (wasResolvedByRetracted && !hasRemainingClientEv) {
        nextStatus = "Unclear";
      }
    }

    let nextResolution = finding.resolution ?? null;
    if (nextStatus !== finding.status) {
      const prevHistory = finding.resolution?.history ?? [];
      nextResolution = {
        state: finding.status === "Confirmed" ? "reopened" : "unresolved",
        history: [
          ...prevHistory,
          {
            previous_status: finding.status,
            new_status: nextStatus,
            source: "validator",
            source_id: "validator",
            evidence_index: null,
            explanation: `Client answer '${answerId}' was retracted.`,
          },
        ],
      };
    }

    return {
      ...finding,
      status: nextStatus,
      evidence: remainingEvidence,
      resolution: nextResolution,
      quote: firstEv ? firstEv.quote : null,
      quote_start: firstEv ? firstEv.quote_start : null,
      quote_end: firstEv ? firstEv.quote_end : null,
      quote_2: secondEv ? secondEv.quote : null,
      quote_2_start: secondEv ? secondEv.quote_start : null,
      quote_2_end: secondEv ? secondEv.quote_end : null,
    };
  });

  if (affectedParams.size === 0) {
    return currentResult;
  }

  return synchronizeWorkspaceResult(
    { ...currentResult, findings: nextFindings },
    nextFindings,
    Array.from(affectedParams),
    manualBriefOverrides
  );
}
