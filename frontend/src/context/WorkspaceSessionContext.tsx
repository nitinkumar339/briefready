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
import type { AnalysisResult, Finding, ProjectBrief } from "@/types/analysis";

export const SAMPLE_REQUEST =
  "Hi! We need a modern e-commerce website for our local bakery with online payments and a daily pastry menu. Maybe let customers log in for loyalty points, but keep it a simple static site if possible. Looking to launch next month.";

/**
 * Reproduces the exact input string normalized and validated by the backend:
 * 1. `AnalyzeRequest.must_not_be_blank` runs `value.strip()`.
 * 2. `_merge_client_answers` keeps non-empty trimmed answers in insertion order
 *    and appends `[Client Clarification Answers]\n<param_id>: <answer.strip()>`.
 */
export function buildAnalyzedTextSnapshot(
  rawText: string,
  clientAnswers?: Record<string, string>
): string {
  const stripped = rawText.trim();
  if (!clientAnswers) {
    return stripped;
  }

  const nonEmpty = Object.entries(clientAnswers)
    .filter(([, answer]) => Boolean(answer && answer.trim()))
    .map(([paramId, answer]) => `${paramId}: ${answer.trim()}`);

  if (nonEmpty.length === 0) {
    return stripped;
  }

  return `${stripped}\n\n[Client Clarification Answers]\n${nonEmpty.join("\n")}`;
}

interface WorkspaceSessionContextValue {
  text: string;
  setText: (value: string) => void;
  analyzedText: string;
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
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const requestIdRef = useRef(0);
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
    setResult(null);
    setError(null);
    setIsLoading(false);
  }, []);

  const runAnalysis = useCallback(
    async (includeAnswers: boolean) => {
      if (isAnalyzingRef.current) {
        return;
      }

      if (!text.trim()) {
        setError("Please paste a project request before analyzing.");
        return;
      }

      isAnalyzingRef.current = true;
      const requestId = ++requestIdRef.current;
      const requestText = text;
      const answersSnapshot = includeAnswers ? { ...clientAnswers } : undefined;
      const expectedAnalyzedText = buildAnalyzedTextSnapshot(
        requestText,
        answersSnapshot
      );

      setIsLoading(true);
      setError(null);
      try {
        const data = await analyzeProjectRequest({
          text: requestText,
          client_answers: answersSnapshot,
        });
        if (requestId !== requestIdRef.current) {
          return;
        }
        setAnalyzedText(expectedAnalyzedText);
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
    [text, clientAnswers]
  );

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
