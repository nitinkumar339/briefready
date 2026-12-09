"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ApiCancelledError, analyzeProjectRequest } from "@/lib/api";
import {
  buildClientAnswerSubmission,
  getActiveClientAnswers,
  retractClientAnswer,
  retractEvidenceFromResult,
  synchronizeWorkspaceResult,
  type ManagedClientAnswer,
} from "@/lib/workspaceSync";
import type {
  AnalysisResult,
  ClientAnswer,
  Finding,
  ProjectBrief,
} from "@/types/analysis";

export const SAMPLE_REQUEST =
  "Hi! We need a modern e-commerce website for our local bakery with online payments and a daily pastry menu. Maybe let customers log in for loyalty points, but keep it a simple static site if possible. Looking to launch next month.";

export const SAMPLE_PROJECT_PRESETS = [
  {
    id: "website-development",
    title: "Website Development",
    subtitle: "Marketing site with pages, timeline & open gaps",
    prompt:
      "We need a modern marketing website for our architecture studio. Pages: Home, Portfolio, About, and Contact with a project inquiry form. Target launch in 6 weeks.",
  },
  {
    id: "ecommerce-store",
    title: "E-commerce Store",
    subtitle: "Online payments, loyalty & scope conflict",
    prompt: SAMPLE_REQUEST,
  },
  {
    id: "mobile-app",
    title: "Mobile App",
    subtitle: "Out-of-scope native app classification check",
    prompt:
      "We need a native iOS and Android mobile app for on-demand fitness coaching with live video sessions, push notifications, and Stripe subscriptions. Budget is $12,000.",
  },
] as const;

interface WorkspaceSessionContextValue {
  text: string;
  setText: (value: string) => void;
  analyzedText: string;
  answersById: Record<string, string>;
  clientAnswers: Record<string, string>;
  submittedAnswers: ClientAnswer[];
  setClientAnswer: (parameterId: string, value: string) => void;
  retractSubmittedAnswer: (answerId: string) => void;
  result: AnalysisResult | null;
  isLoading: boolean;
  error: string | null;
  loadSampleRequest: (sampleText?: string) => void;
  clearSession: () => void;
  cancelAnalysis: () => void;
  runAnalysis: (includeAnswers: boolean) => Promise<void>;
  updateFinding: (
    index: number,
    updated: Finding,
    manualBriefValue?: string
  ) => void;
  dismissFinding: (index: number) => void;
  updateBrief: (updatedBrief: ProjectBrief) => void;
}

const WorkspaceSessionContext = createContext<WorkspaceSessionContextValue | null>(
  null
);

export function WorkspaceSessionProvider({ children }: { children: ReactNode }) {
  const [text, setText] = useState("");
  const [analyzedText, setAnalyzedText] = useState("");
  const [clientAnswers, setClientAnswers] = useState<Record<string, string>>({});
  const [managedAnswers, setManagedAnswers] = useState<ManagedClientAnswer[]>([]);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const requestIdRef = useRef(0);
  const answerSeqRef = useRef(0);
  const isAnalyzingRef = useRef(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const manualBriefOverridesRef = useRef<Record<string, string>>({});

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
      abortControllerRef.current = null;
    };
  }, []);

  const setClientAnswer = useCallback((parameterId: string, value: string) => {
    setClientAnswers((prev) => ({ ...prev, [parameterId]: value }));
  }, []);

  const retractSubmittedAnswer = useCallback((answerId: string) => {
    setManagedAnswers((prev) => retractClientAnswer(prev, answerId));
    setResult((prev) =>
      prev
        ? retractEvidenceFromResult(
            prev,
            answerId,
            manualBriefOverridesRef.current
          )
        : prev
    );
  }, []);

  const cancelAnalysis = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    requestIdRef.current += 1;
    isAnalyzingRef.current = false;
    setIsLoading(false);
    setError(null);
  }, []);

  const clearSession = useCallback(() => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    requestIdRef.current += 1;
    isAnalyzingRef.current = false;
    setText("");
    setAnalyzedText("");
    setClientAnswers({});
    setManagedAnswers([]);
    manualBriefOverridesRef.current = {};
    setResult(null);
    setError(null);
    setIsLoading(false);
  }, []);

  const loadSampleRequest = useCallback((sampleText?: string) => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    requestIdRef.current += 1;
    isAnalyzingRef.current = false;
    setText(typeof sampleText === "string" ? sampleText : SAMPLE_REQUEST);
    setAnalyzedText("");
    setClientAnswers({});
    setManagedAnswers([]);
    manualBriefOverridesRef.current = {};
    setResult(null);
    setError(null);
    setIsLoading(false);
  }, []);

  const runAnalysis = useCallback(
    async (includeAnswers: boolean) => {
      if (isAnalyzingRef.current) {
        return;
      }

      const trimmedRequest = text.trim();
      if (!trimmedRequest) {
        setError("Please paste a project request before analyzing.");
        return;
      }

      let nextManaged: ManagedClientAnswer[] = [];
      let nextAnswers: ClientAnswer[] = [];
      let nextSeq = answerSeqRef.current;
      let consumedDraftParams: string[] = [];
      let prevFindings: Finding[] = [];

      if (includeAnswers) {
        const submission = buildClientAnswerSubmission({
          managedAnswers,
          draftAnswers: clientAnswers,
          nextSeq: answerSeqRef.current,
        });
        if (!submission.ok) {
          setError(submission.error);
          return;
        }
        nextManaged = submission.nextManagedAnswers;
        nextAnswers = submission.payloadAnswers;
        nextSeq = submission.nextSeq;
        consumedDraftParams = submission.consumedDraftParams;
        prevFindings = result?.findings ?? [];
      }

      abortControllerRef.current?.abort();
      const controller = new AbortController();
      abortControllerRef.current = controller;

      isAnalyzingRef.current = true;
      const requestId = ++requestIdRef.current;

      setIsLoading(true);
      setError(null);
      try {
        const data = await analyzeProjectRequest(
          {
            text: trimmedRequest,
            client_answers: nextAnswers,
            previous_findings: prevFindings,
          },
          { signal: controller.signal }
        );
        if (requestId !== requestIdRef.current) {
          return;
        }
        answerSeqRef.current = nextSeq;
        manualBriefOverridesRef.current = {};
        setAnalyzedText(trimmedRequest);
        setManagedAnswers(includeAnswers ? nextManaged : []);
        if (includeAnswers && consumedDraftParams.length > 0) {
          setClientAnswers((prev) => {
            const nextDrafts = { ...prev };
            for (const paramId of consumedDraftParams) {
              delete nextDrafts[paramId];
            }
            return nextDrafts;
          });
        } else if (!includeAnswers) {
          setClientAnswers({});
        }
        setResult(data);
      } catch (err) {
        if (requestId !== requestIdRef.current || err instanceof ApiCancelledError) {
          return;
        }
        setError(
          err instanceof Error ? err.message : "Failed to analyze project request."
        );
      } finally {
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
        }
        if (requestId === requestIdRef.current) {
          isAnalyzingRef.current = false;
          setIsLoading(false);
        }
      }
    },
    [text, clientAnswers, managedAnswers, result]
  );

  const submittedAnswers = useMemo<ClientAnswer[]>(
    () => getActiveClientAnswers(managedAnswers),
    [managedAnswers]
  );

  const answersById = useMemo<Record<string, string>>(() => {
    const map: Record<string, string> = {};
    for (const ans of managedAnswers) {
      map[ans.answer_id] = ans.text;
    }
    return map;
  }, [managedAnswers]);

  const updateFinding = useCallback(
    (index: number, updated: Finding, manualBriefValue?: string) => {
      setResult((prev) => {
        if (!prev || index < 0 || index >= prev.findings.length) return prev;
        const previousFinding = prev.findings[index];
        const nextFindings = [...prev.findings];
        nextFindings[index] = updated;
        const affectedParams = Array.from(
          new Set([previousFinding.parameter_id, updated.parameter_id])
        );
        if (updated.status === "Confirmed") {
          const trimmedManual = manualBriefValue?.trim();
          if (trimmedManual) {
            manualBriefOverridesRef.current = {
              ...manualBriefOverridesRef.current,
              [updated.parameter_id]: trimmedManual,
            };
          }
        } else {
          const nextOverrides = { ...manualBriefOverridesRef.current };
          delete nextOverrides[previousFinding.parameter_id];
          delete nextOverrides[updated.parameter_id];
          manualBriefOverridesRef.current = nextOverrides;
        }
        return synchronizeWorkspaceResult(
          prev,
          nextFindings,
          affectedParams,
          manualBriefOverridesRef.current
        );
      });
    },
    []
  );

  const dismissFinding = useCallback((index: number) => {
    setResult((prev) => {
      if (!prev || index < 0 || index >= prev.findings.length) return prev;
      const dismissedFinding = prev.findings[index];
      const nextFindings = prev.findings.filter((_, idx) => idx !== index);
      const nextOverrides = { ...manualBriefOverridesRef.current };
      delete nextOverrides[dismissedFinding.parameter_id];
      manualBriefOverridesRef.current = nextOverrides;
      return synchronizeWorkspaceResult(
        prev,
        nextFindings,
        [dismissedFinding.parameter_id],
        manualBriefOverridesRef.current
      );
    });
  }, []);

  const updateBrief = useCallback((updatedBrief: ProjectBrief) => {
    setResult((prev) => {
      if (!prev) return prev;
      return { ...prev, brief: updatedBrief };
    });
  }, []);

  const value = useMemo<WorkspaceSessionContextValue>(
    () => ({
      text,
      setText,
      analyzedText,
      answersById,
      clientAnswers,
      submittedAnswers,
      setClientAnswer,
      retractSubmittedAnswer,
      result,
      isLoading,
      error,
      loadSampleRequest,
      clearSession,
      cancelAnalysis,
      runAnalysis,
      updateFinding,
      dismissFinding,
      updateBrief,
    }),
    [
      text,
      analyzedText,
      answersById,
      clientAnswers,
      submittedAnswers,
      setClientAnswer,
      retractSubmittedAnswer,
      result,
      isLoading,
      error,
      loadSampleRequest,
      clearSession,
      cancelAnalysis,
      runAnalysis,
      updateFinding,
      dismissFinding,
      updateBrief,
    ]
  );

  return (
    <WorkspaceSessionContext.Provider value={value}>
      {children}
    </WorkspaceSessionContext.Provider>
  );
}

export function useWorkspaceSession(): WorkspaceSessionContextValue {
  const ctx = useContext(WorkspaceSessionContext);
  if (!ctx) {
    throw new Error(
      "useWorkspaceSession must be used within WorkspaceSessionProvider"
    );
  }
  return ctx;
}
