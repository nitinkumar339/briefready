import assert from "node:assert/strict";
import test from "node:test";
import {
  buildClientAnswerSubmission,
  getActiveClientAnswers,
  retractClientAnswer,
  retractEvidenceFromResult,
  synchronizeWorkspaceResult,
  type ManagedClientAnswer,
} from "../src/lib/workspaceSync";
import {
  DRAFT_NOTICE,
  MAX_CLIENT_ANSWERS,
  MAX_CLIENT_ANSWER_CHARS,
  MAX_TOTAL_CLIENT_ANSWER_CHARS,
  TO_BE_CONFIRMED,
  type AnalysisResult,
  type Finding,
} from "../src/types/analysis";

function makeEmptyResult(): AnalysisResult {
  return {
    project_type: "Website",
    classification_confidence: 0.95,
    findings: [],
    questions: [],
    brief: {
      draft_notice: DRAFT_NOTICE,
      project_type: "Website",
      project_objective: TO_BE_CONFIRMED,
      target_audience: TO_BE_CONFIRMED,
      website_type: TO_BE_CONFIRMED,
      pages_and_scope: [TO_BE_CONFIRMED],
      features: [TO_BE_CONFIRMED],
      user_authentication: TO_BE_CONFIRMED,
      payment_gateway: TO_BE_CONFIRMED,
      design_direction: TO_BE_CONFIRMED,
      responsive_requirements: TO_BE_CONFIRMED,
      integrations: [TO_BE_CONFIRMED],
      content_responsibility: TO_BE_CONFIRMED,
      technology_constraints: TO_BE_CONFIRMED,
      hosting_and_deployment: TO_BE_CONFIRMED,
      timeline: TO_BE_CONFIRMED,
      budget: TO_BE_CONFIRMED,
      maintenance: TO_BE_CONFIRMED,
    },
    warnings: [],
  };
}

test("client-answer history preserves committed answers when new draft inputs are blank", () => {
  const initialManaged: ManagedClientAnswer[] = [
    {
      answer_id: "ans_timeline_1",
      parameter_id: "timeline",
      text: "Launch by June 30, 2027",
      status: "active",
    },
  ];

  const sub = buildClientAnswerSubmission({
    managedAnswers: initialManaged,
    draftAnswers: {
      timeline: "   ",
      budget: "",
      website_type: "B2B Marketing Website",
    },
    nextSeq: 1,
  });

  assert.equal(sub.ok, true);
  if (!sub.ok) return;

  assert.deepEqual(sub.payloadAnswers, [
    {
      answer_id: "ans_timeline_1",
      parameter_id: "timeline",
      text: "Launch by June 30, 2027",
    },
    {
      answer_id: "ans_website_type_2",
      parameter_id: "website_type",
      text: "B2B Marketing Website",
    },
  ]);
  assert.deepEqual(sub.consumedDraftParams, ["website_type"]);
});

test("scalar answer replacement marks old answer superseded and excludes it from outgoing payload", () => {
  const initialManaged: ManagedClientAnswer[] = [
    {
      answer_id: "ans_payment_gateway_1",
      parameter_id: "payment_gateway",
      text: "Use Stripe.",
      status: "active",
    },
  ];

  const sub = buildClientAnswerSubmission({
    managedAnswers: initialManaged,
    draftAnswers: { payment_gateway: "Use Razorpay instead." },
    nextSeq: 1,
  });

  assert.equal(sub.ok, true);
  if (!sub.ok) return;

  assert.equal(sub.nextManagedAnswers[0].status, "superseded");
  assert.equal(sub.nextManagedAnswers[0].superseded_by, "ans_payment_gateway_2");
  assert.equal(sub.nextManagedAnswers[1].status, "active");
  assert.deepEqual(sub.payloadAnswers, [
    {
      answer_id: "ans_payment_gateway_2",
      parameter_id: "payment_gateway",
      text: "Use Razorpay instead.",
    },
  ]);
});

test("additive list parameters preserve multiple entries across passes", () => {
  const initialManaged: ManagedClientAnswer[] = [
    {
      answer_id: "ans_features_1",
      parameter_id: "features",
      text: "Online class booking",
      status: "active",
    },
  ];

  const sub = buildClientAnswerSubmission({
    managedAnswers: initialManaged,
    draftAnswers: { features: "Waitlist email notifications" },
    nextSeq: 1,
  });

  assert.equal(sub.ok, true);
  if (!sub.ok) return;

  assert.deepEqual(
    sub.payloadAnswers.map((a) => [a.answer_id, a.text]),
    [
      ["ans_features_1", "Online class booking"],
      ["ans_features_2", "Waitlist email notifications"],
    ]
  );
});

test("explicit retraction retires only targeted answer from outgoing payload", () => {
  const initialManaged: ManagedClientAnswer[] = [
    {
      answer_id: "ans_features_1",
      parameter_id: "features",
      text: "Blog section",
      status: "active",
    },
    {
      answer_id: "ans_features_2",
      parameter_id: "features",
      text: "Contact form",
      status: "active",
    },
  ];

  const retracted = retractClientAnswer(initialManaged, "ans_features_1");
  assert.equal(retracted[0].status, "retracted");
  assert.deepEqual(getActiveClientAnswers(retracted), [
    {
      answer_id: "ans_features_2",
      parameter_id: "features",
      text: "Contact form",
    },
  ]);
});

test("client-answer builder enforces raw individual char, count, and total char limits", () => {
  const tooLong = buildClientAnswerSubmission({
    managedAnswers: [],
    draftAnswers: { timeline: "x" + " ".repeat(MAX_CLIENT_ANSWER_CHARS) },
    nextSeq: 0,
  });
  assert.equal(tooLong.ok, false);

  const fullList: ManagedClientAnswer[] = Array.from(
    { length: MAX_CLIENT_ANSWERS },
    (_, idx) => ({
      answer_id: `ans_features_${idx + 1}`,
      parameter_id: "features",
      text: `Feature ${idx + 1}`,
      status: "active" as const,
    })
  );
  const tooMany = buildClientAnswerSubmission({
    managedAnswers: fullList,
    draftAnswers: { timeline: "June" },
    nextSeq: MAX_CLIENT_ANSWERS,
  });
  assert.equal(tooMany.ok, false);

  const maxChunk = "a".repeat(MAX_CLIENT_ANSWER_CHARS);
  const fullChunks = Math.floor(MAX_TOTAL_CLIENT_ANSWER_CHARS / MAX_CLIENT_ANSWER_CHARS);
  const nearTotal: ManagedClientAnswer[] = Array.from(
    { length: fullChunks },
    (_, idx) => ({
      answer_id: `ans_features_${idx + 1}`,
      parameter_id: "features",
      text: maxChunk,
      status: "active" as const,
    })
  );
  const overTotal = buildClientAnswerSubmission({
    managedAnswers: nearTotal,
    draftAnswers: { timeline: "overflow" },
    nextSeq: fullChunks,
  });
  assert.equal(overTotal.ok, false);
});

test("synchronizeWorkspaceResult updates brief and questions atomically on finding edit and dismissal", () => {
  const base = makeEmptyResult();
  const confirmedTl: Finding = {
    finding_id: "finding:timeline",
    parameter_id: "timeline",
    label: "Timeline",
    status: "Confirmed",
    evidence: [
      {
        source: "original_request",
        source_id: "original_request",
        quote: "June 30",
        quote_start: 0,
        quote_end: 7,
      },
    ],
    reason: "Confirmed date.",
    priority: "Blocker",
    applicability: "Applicable",
  };
  const unclearBudget: Finding = {
    finding_id: "finding:budget",
    parameter_id: "budget",
    label: "Budget",
    status: "Unclear",
    evidence: [
      {
        source: "original_request",
        source_id: "original_request",
        quote: "reasonable budget",
        quote_start: 10,
        quote_end: 27,
      },
    ],
    reason: "Vague budget.",
    priority: "Blocker",
    applicability: "Applicable",
    vague_term: "reasonable",
  };

  base.findings = [confirmedTl, unclearBudget];
  base.brief.timeline = "June 30";
  base.brief.project_objective = "Manual user objective edit";
  base.questions = [
    { parameter_id: "budget", text: "What numeric budget range?", priority: "Blocker" },
  ];

  // 1. Edit confirmed timeline -> Unclear: resets brief.timeline to TO_BE_CONFIRMED and adds timeline question,
  // while leaving unrelated manually edited project_objective intact
  const editedFindings = [
    { ...confirmedTl, status: "Unclear" as const, reason: "Needs verification." },
    unclearBudget,
  ];
  const afterEdit = synchronizeWorkspaceResult(base, editedFindings, ["timeline"]);
  assert.equal(afterEdit.brief.timeline, TO_BE_CONFIRMED);
  assert.equal(afterEdit.brief.project_objective, "Manual user objective edit");
  assert.deepEqual(
    afterEdit.questions.map((q) => q.parameter_id),
    ["budget", "timeline"]
  );

  // 2. Dismiss unclearBudget -> removes budget question cleanly
  const afterDismiss = synchronizeWorkspaceResult(
    afterEdit,
    [afterEdit.findings[0]],
    ["budget"]
  );
  assert.deepEqual(
    afterDismiss.questions.map((q) => q.parameter_id),
    ["timeline"]
  );
  assert.equal(afterDismiss.brief.budget, TO_BE_CONFIRMED);

  // 3. Dismiss remaining timeline finding -> empties findings and questions
  const afterDismissAll = synchronizeWorkspaceResult(afterDismiss, [], ["timeline"]);
  assert.equal(afterDismissAll.findings.length, 0);
  assert.equal(afterDismissAll.questions.length, 0);
  assert.equal(afterDismissAll.brief.timeline, TO_BE_CONFIRMED);
});

test("stale request ID protection prevents superseded or cancelled responses from clearing active loading state", () => {
  // Simulates WorkspaceSessionContext requestIdRef/isLoading ownership guard
  let currentRequestId = 0;
  let isLoading = false;
  let appliedResult: string | null = null;

  const startRequest = () => {
    const reqId = ++currentRequestId;
    isLoading = true;
    return {
      reqId,
      finishSuccess(payload: string) {
        if (reqId === currentRequestId) {
          appliedResult = payload;
        }
      },
      finishFinally() {
        if (reqId === currentRequestId) {
          isLoading = false;
        }
      },
    };
  };

  const r1 = startRequest();
  const r2 = startRequest(); // supersedes r1
  r1.finishSuccess("stale-r1");
  r1.finishFinally();
  assert.equal(appliedResult, null);
  assert.equal(isLoading, true); // r1 must NOT clear r2's active loading state

  r2.finishSuccess("fresh-r2");
  r2.finishFinally();
  assert.equal(appliedResult, "fresh-r2");
  assert.equal(isLoading, false);
});

test("retractEvidenceFromResult removes only targeted answer evidence and resynchronizes Brief and Questions", () => {
  const base = makeEmptyResult();
  const wtFinding: Finding = {
    finding_id: "finding:website_type",
    parameter_id: "website_type",
    label: "Website Type",
    status: "Confirmed",
    evidence: [
      {
        source: "client_answer",
        source_id: "ans_wt_1",
        quote: "E-commerce bakery site",
        quote_start: 0,
        quote_end: 22,
      },
      {
        source: "original_request",
        source_id: "original_request",
        quote: "modern website",
        quote_start: 10,
        quote_end: 24,
      },
    ],
    quote: "E-commerce bakery site",
    quote_start: 0,
    quote_end: 22,
    reason: "Clarified by client.",
    priority: "Blocker",
    applicability: "Applicable",
    resolution: {
      state: "resolved",
      history: [
        {
          previous_status: "Unclear",
          new_status: "Confirmed",
          source: "client_answer",
          source_id: "ans_wt_1",
          evidence_index: 0,
          explanation: "Resolved by ans_wt_1.",
        },
      ],
    },
  };
  const featuresFinding: Finding = {
    finding_id: "finding:features",
    parameter_id: "features",
    label: "Features",
    status: "Confirmed",
    evidence: [
      {
        source: "client_answer",
        source_id: "ans_wt_1",
        quote: "Online ordering",
        quote_start: 0,
        quote_end: 15,
      },
      {
        source: "client_answer",
        source_id: "ans_feat_2",
        quote: "Daily pastry menu",
        quote_start: 0,
        quote_end: 17,
      },
    ],
    quote: "Online ordering",
    quote_start: 0,
    quote_end: 15,
    reason: "Multiple features confirmed.",
    priority: "Blocker",
    applicability: "Applicable",
  };

  base.findings = [wtFinding, featuresFinding];
  base.brief.website_type = "E-commerce bakery site";
  base.brief.features = ["Online ordering", "Daily pastry menu"];

  const afterRetract = retractEvidenceFromResult(base, "ans_wt_1");

  const nextWt = afterRetract.findings.find((f) => f.parameter_id === "website_type")!;
  assert.equal(nextWt.finding_id, "finding:website_type");
  assert.equal(nextWt.status, "Unclear");
  assert.deepEqual(
    nextWt.evidence?.map((e) => [e.source, e.source_id]),
    [["original_request", "original_request"]]
  );
  assert.equal(nextWt.quote, "modern website");
  assert.equal(nextWt.resolution?.state, "reopened");
  assert.equal(nextWt.resolution?.history.length, 2);
  assert.equal(afterRetract.brief.website_type, TO_BE_CONFIRMED);
  assert.ok(afterRetract.questions.some((q) => q.parameter_id === "website_type"));

  // Evidence for answer B (ans_feat_2) remains intact
  const nextFeat = afterRetract.findings.find((f) => f.parameter_id === "features")!;
  assert.equal(nextFeat.status, "Confirmed");
  assert.deepEqual(
    nextFeat.evidence?.map((e) => e.source_id),
    ["ans_feat_2"]
  );
  assert.deepEqual(afterRetract.brief.features, ["Daily pastry menu"]);
});

test("manual brief override updates brief for evidence-less finding without fabricating evidence and clears on reopen or dismiss", () => {
  const base = makeEmptyResult();
  const missingDesign: Finding = {
    finding_id: "finding:design_direction",
    parameter_id: "design_direction",
    label: "Design Direction",
    status: "Missing",
    evidence: [],
    quote: null,
    reason: "Design Direction was not specified in the project request.",
    priority: "Important",
    applicability: "Applicable",
  };

  base.findings = [missingDesign];
  base.questions = [
    { parameter_id: "design_direction", text: "Share design references?", priority: "Important" },
  ];

  // Confirm evidence-less finding with explicit manual Brief value
  const confirmedDesign: Finding = {
    ...missingDesign,
    status: "Confirmed",
    reason: "Client verbally confirmed minimalist Scandinavian style.",
  };
  const overrides = { design_direction: "Minimalist Scandinavian light theme" };

  const afterConfirm = synchronizeWorkspaceResult(
    base,
    [confirmedDesign],
    ["design_direction"],
    overrides
  );
  assert.equal(afterConfirm.brief.design_direction, "Minimalist Scandinavian light theme");
  assert.equal(afterConfirm.findings[0].evidence?.length ?? 0, 0);
  assert.equal(afterConfirm.findings[0].quote ?? null, null);
  assert.equal(afterConfirm.questions.length, 0);

  // Reopening to Unclear invalidates the manual override
  const reopenedDesign: Finding = { ...confirmedDesign, status: "Unclear" };
  const afterReopen = synchronizeWorkspaceResult(
    afterConfirm,
    [reopenedDesign],
    ["design_direction"],
    overrides
  );
  assert.equal(afterReopen.brief.design_direction, TO_BE_CONFIRMED);
  assert.equal(afterReopen.questions.length, 1);

  // Dismissing clears the Brief field even if override record had an entry
  const afterDismiss = synchronizeWorkspaceResult(
    afterConfirm,
    [],
    ["design_direction"],
    overrides
  );
  assert.equal(afterDismiss.brief.design_direction, TO_BE_CONFIRMED);
  assert.equal(afterDismiss.questions.length, 0);
});
