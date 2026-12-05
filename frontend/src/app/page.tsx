"use client";

import { useState } from "react";
import { DraftBriefEditor } from "@/components/DraftBriefEditor";
import { FindingsPanel } from "@/components/FindingsPanel";
import { QuestionsPanel } from "@/components/QuestionsPanel";
import { analyzeProjectRequest } from "@/lib/api";
import {
  MAX_INPUT_CHARS,
  type AnalysisResult,
  type Finding,
  type ProjectBrief,
} from "@/types/analysis";

const SAMPLE_REQUEST =
  "Hi! We need a modern e-commerce website for our local bakery with online payments and a daily pastry menu. Maybe let customers log in for loyalty points, but keep it a simple static site if possible. Looking to launch next month.";

export default function HomePage() {
  const [text, setText] = useState("");
  const [clientAnswers, setClientAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runAnalysis = async (includeAnswers: boolean) => {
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
  };

  const handleUpdateFinding = (index: number, updated: Finding) => {
    if (!result) return;
    const next = [...result.findings];
    next[index] = updated;
    setResult({ ...result, findings: next });
  };

  const handleDismissFinding = (index: number) => {
    if (!result) return;
    setResult({
      ...result,
      findings: result.findings.filter((_, idx) => idx !== index),
    });
  };

  const handleBriefChange = (updatedBrief: ProjectBrief) => {
    if (!result) return;
    setResult({ ...result, brief: updatedBrief });
  };

  return (
    <main className="min-h-screen bg-slate-50 py-8 text-slate-900">
      <div className="mx-auto max-w-6xl space-y-6 px-4 sm:px-6">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              BriefReady
            </h1>
            <p className="text-sm text-slate-600">
              Evidence-first project brief generator — Team ChakraView
            </p>
          </div>
          <button
            type="button"
            onClick={() => setText(SAMPLE_REQUEST)}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            Load Sample Request
          </button>
        </header>

        <div className="rounded-md border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-950">
          <strong>Human Review Required:</strong> AI-generated findings and draft
          briefs are decision aids. Verify all evidence quotes and client
          clarifications before sending or agreeing to scope.
        </div>

        <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between">
            <label
              htmlFor="project-request"
              className="text-sm font-semibold text-slate-900"
            >
              Raw Client Project Request
            </label>
            <span className="text-xs text-slate-500">
              {text.length} / {MAX_INPUT_CHARS} chars
            </span>
          </div>
          <textarea
            id="project-request"
            rows={6}
            maxLength={MAX_INPUT_CHARS}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Paste a raw project request from email, chat, or meeting notes..."
            className="mt-2 w-full rounded-md border border-slate-300 p-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none"
          />
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-slate-500">
              Requests are processed in memory and not stored in a database.
            </p>
            <button
              type="button"
              onClick={() => runAnalysis(false)}
              disabled={isLoading || !text.trim()}
              className="rounded-md bg-slate-900 px-5 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {isLoading ? "Analyzing..." : "Analyze Request"}
            </button>
          </div>
        </section>

        {error && (
          <div
            role="alert"
            className="rounded-md border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900"
          >
            {error}
          </div>
        )}

        {result && (
          <div className="space-y-6">
            <section className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex flex-wrap items-center gap-4">
                <div>
                  <span className="block text-xs text-slate-500">Project Type</span>
                  <span className="text-sm font-semibold text-slate-900">
                    {result.project_type ?? "Undetermined"}
                  </span>
                </div>
                <div>
                  <span className="block text-xs text-slate-500">
                    Classification Confidence
                  </span>
                  <span className="text-sm font-semibold text-slate-900">
                    {Math.round(result.classification_confidence * 100)}%
                  </span>
                </div>
              </div>
              {result.warnings.length > 0 && (
                <div className="w-full rounded border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
                  <strong>Pipeline Warnings:</strong>
                  <ul className="mt-1 list-disc pl-4">
                    {result.warnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="lg:col-span-7">
                <FindingsPanel
                  findings={result.findings}
                  originalText={text}
                  onUpdateFinding={handleUpdateFinding}
                  onDismissFinding={handleDismissFinding}
                />
              </div>
              <div className="space-y-6 lg:col-span-5">
                <QuestionsPanel
                  questions={result.questions}
                  clientAnswers={clientAnswers}
                  onAnswerChange={(paramId, value) =>
                    setClientAnswers((prev) => ({ ...prev, [paramId]: value }))
                  }
                  onRerunAnalysis={() => runAnalysis(true)}
                  isLoading={isLoading}
                />
              </div>
            </div>

            <DraftBriefEditor
              brief={result.brief}
              questions={result.questions}
              onChange={handleBriefChange}
            />
          </div>
        )}
      </div>
    </main>
  );
}
