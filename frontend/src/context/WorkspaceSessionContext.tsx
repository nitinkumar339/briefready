"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { analyzeProjectRequest } from "@/lib/api";
import type { AnalysisResult, Finding, ProjectBrief } from "@/types/analysis";

export const SAMPLE_REQUEST =
  "Hi! We need a modern e-commerce website for our local bakery with online payments and a daily pastry menu. Maybe let customers log in for loyalty points, but keep it a simple static site if possible. Looking to launch next month.";

interface WorkspaceSessionContextValue {
  text: string;
  setText: (value: string) => void;
  clientAnswers: Record<string, string>;
  setClientAnswer: (parameterId: string, value: string) => void;
  result: AnalysisResult | null;
  isLoading: boolean;
  error: string | null;
  loadSampleRequest: () => void;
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
  const [clientAnswers, setClientAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const setClientAnswer = useCallback((parameterId: string, value: string) => {
    setClientAnswers((prev) => ({ ...prev, [parameterId]: value }));
  }, []);

  const loadSampleRequest = useCallback(() => {
    setText(SAMPLE_REQUEST);
  }, []);

  const runAnalysis = useCallback(
    async (includeAnswers: boolean) => {
      if (!text.trim()) {
        setError("Please paste a project request before analyzing.");
        return;
      }

      setIsLoading(true);
      setError(null);
      try {
        const data = await analyzeProjectRequest({
          text,
          client_answers: includeAnswers ? clientAnswers : undefined,
        });
        setResult(data);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to analyze project request."
        );
      } finally {
        setIsLoading(false);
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
      clientAnswers,
      setClientAnswer,
      result,
      isLoading,
      error,
      loadSampleRequest,
      runAnalysis,
      updateFinding,
      dismissFinding,
      updateBrief,
    }),
    [
      text,
      clientAnswers,
      setClientAnswer,
      result,
      isLoading,
      error,
      loadSampleRequest,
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
