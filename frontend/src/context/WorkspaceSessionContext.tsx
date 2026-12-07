"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { analyzeProjectRequest } from "@/lib/api";
import {
  MAX_CLIENT_ANSWERS,
  MAX_CLIENT_ANSWER_CHARS,
  MAX_TOTAL_CLIENT_ANSWER_CHARS,
  type AnalysisResult,
  type ClientAnswer,
  type Finding,
  type ProjectBrief,
} from "@/types/analysis";

export const SAMPLE_REQUEST =
  "Hi! We need a modern e-commerce website for our local bakery with online payments and a daily pastry menu. Maybe let customers log in for loyalty points, but keep it a simple static site if possible. Looking to launch next month.";

interface WorkspaceSessionContextValue {
  text: string;
  setText: (value: string) => void;
  analyzedText: string;
  answersById: Record<string, string>;
  clientAnswers: Record<string, string>;
  setClientAnswer: (parameterId: string, value: string) => void;
  result: AnalysisResult | null;
  isLoading: boolean;
  error: string | null;
  loadSampleRequest: () => void;
  clearSession: () => void;
  runAnalysis: (includeAnswers: boolean) => Promise<void>;
  updateFinding: (index: number, updated: Finding) => void;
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
  const [analyzedAnswers, setAnalyzedAnswers] = useState<ClientAnswer[]>([]);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const requestIdRef = useRef(0);
  const answerSeqRef = useRef(0);
  const isAnalyzingRef = useRef(false);

  const setClientAnswer = useCallback((parameterId: string, value: string) => {
    setClientAnswers((prev) => ({ ...prev, [parameterId]: value }));
  }, []);

  const clearSession = useCallback(() => {
    requestIdRef.current += 1;
    isAnalyzingRef.current = false;
    setText("");
    setAnalyzedText("");
    setClientAnswers({});
    setAnalyzedAnswers([]);
    setResult(null);
    setError(null);
    setIsLoading(false);
  }, []);

  const loadSampleRequest = useCallback(() => {
    requestIdRef.current += 1;
    isAnalyzingRef.current = false;
    setText(SAMPLE_REQUEST);
    setAnalyzedText("");
    setClientAnswers({});
    setAnalyzedAnswers([]);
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

      let nextAnswers: ClientAnswer[] = [];
      let prevFindings: Finding[] = [];

      if (includeAnswers) {
        const previousByParam = new Map<string, ClientAnswer>();
        for (const prevAns of analyzedAnswers) {
          previousByParam.set(prevAns.parameter_id, prevAns);
        }

        const mergedByParam = new Map<string, ClientAnswer>(previousByParam);
        for (const [paramId, rawVal] of Object.entries(clientAnswers)) {
          const trimmedVal = rawVal.trim();
          if (!trimmedVal) {
            mergedByParam.delete(paramId);
            continue;
          }
          if (rawVal.length > MAX_CLIENT_ANSWER_CHARS) {
            setError(
              `Answer for "${paramId}" exceeds ${MAX_CLIENT_ANSWER_CHARS} characters.`
            );
            return;
          }
          const existing = previousByParam.get(paramId);
          if (existing && existing.text === trimmedVal) {
            mergedByParam.set(paramId, existing);
          } else {
            answerSeqRef.current += 1;
            mergedByParam.set(paramId, {
              answer_id: `ans_${paramId}_${answerSeqRef.current}`,
              parameter_id: paramId,
              text: trimmedVal,
            });
          }
        }

        nextAnswers = Array.from(mergedByParam.values());
        if (nextAnswers.length > MAX_CLIENT_ANSWERS) {
          setError(
            `At most ${MAX_CLIENT_ANSWERS} client answers can be submitted.`
          );
          return;
        }
        const totalAnswerChars = nextAnswers.reduce(
          (sum, ans) => sum + ans.text.length,
          0
        );
        if (totalAnswerChars > MAX_TOTAL_CLIENT_ANSWER_CHARS) {
          setError(
            `Combined client answers exceed ${MAX_TOTAL_CLIENT_ANSWER_CHARS} characters.`
          );
          return;
        }

        prevFindings = result?.findings ?? [];
      }

      isAnalyzingRef.current = true;
      const requestId = ++requestIdRef.current;

      setIsLoading(true);
      setError(null);
      try {
        const data = await analyzeProjectRequest({
          text: trimmedRequest,
          client_answers: nextAnswers,
          previous_findings: prevFindings,
        });
        if (requestId !== requestIdRef.current) {
          return;
        }
        setAnalyzedText(trimmedRequest);
        setAnalyzedAnswers(nextAnswers);
        setResult(data);
      } catch (err) {
        if (requestId !== requestIdRef.current) {
          return;
        }
        setError(
          err instanceof Error ? err.message : "Failed to analyze project request."
        );
      } finally {
        if (requestId === requestIdRef.current) {
          isAnalyzingRef.current = false;
          setIsLoading(false);
        }
      }
    },
    [text, clientAnswers, analyzedAnswers, result]
  );

  const answersById = useMemo<Record<string, string>>(() => {
    const map: Record<string, string> = {};
    for (const ans of analyzedAnswers) {
      map[ans.answer_id] = ans.text;
    }
    return map;
  }, [analyzedAnswers]);

  const updateFinding = useCallback((index: number, updated: Finding) => {
    setResult((prev) => {
      if (!prev) return prev;
      const next = [...prev.findings];
      next[index] = updated;
      return { ...prev, findings: next };
    });
  }, []);

  const dismissFinding = useCallback((index: number) => {
    setResult((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        findings: prev.findings.filter((_, idx) => idx !== index),
      };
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
      setClientAnswer,
      result,
      isLoading,
      error,
      loadSampleRequest,
      clearSession,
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
      setClientAnswer,
      result,
      isLoading,
      error,
      loadSampleRequest,
      clearSession,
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
