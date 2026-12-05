"use client";

import { DraftBriefEditor } from "@/components/DraftBriefEditor";
import { FindingsPanel } from "@/components/FindingsPanel";
import { TransitionLink } from "@/components/providers/TransitionShell";
import { QuestionsPanel } from "@/components/QuestionsPanel";
import { useWorkspaceSession } from "@/context/WorkspaceSessionContext";
import { MAX_INPUT_CHARS } from "@/types/analysis";

export function WorkspaceClient() {
  const {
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
  } = useWorkspaceSession();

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
          <div className="flex flex-wrap items-center gap-2.5">
            <TransitionLink
              href="/"
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              Overview
            </TransitionLink>
            <button
              type="button"
              onClick={loadSampleRequest}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              Load Sample Request
            </button>
          </div>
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
                  onUpdateFinding={updateFinding}
                  onDismissFinding={dismissFinding}
                />
              </div>
              <div className="space-y-6 lg:col-span-5">
                <QuestionsPanel
                  questions={result.questions}
                  clientAnswers={clientAnswers}
                  onAnswerChange={setClientAnswer}
                  onRerunAnalysis={() => runAnalysis(true)}
                  isLoading={isLoading}
                />
              </div>
            </div>

            <DraftBriefEditor
              brief={result.brief}
              questions={result.questions}
              onChange={updateBrief}
            />
          </div>
        )}
      </div>
    </main>
  );
}
