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
  } = useWorkspaceSession();

  const hasSessionContent =
    Boolean(text) ||
    Boolean(result) ||
    Boolean(error) ||
    Object.keys(clientAnswers).length > 0;

  const analyzedBaseText = analyzedText.split(
    "\n\n[Client Clarification Answers]\n"
  )[0];
  const hasUnanalyzedEdits =
    Boolean(result) && text.trim() !== analyzedBaseText;
  const nearCharLimit = text.length >= MAX_INPUT_CHARS * 0.9;
  const uniqueWarnings = result ? Array.from(new Set(result.warnings)) : [];

  return (
    <main className="relative min-h-screen overflow-x-clip bg-[#0B0A0D] text-[#FFFFFF]">
      {/* Subtle ambient top warmth consistent with landing page */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-80"
        style={{
          background:
            "radial-gradient(ellipse 65% 55% at 50% 0%, rgba(255, 106, 26, 0.065), transparent 72%)",
        }}
      />

      {/* Lightweight Utility Header */}
      <header className="sticky top-0 z-30 border-b border-white/[0.08] bg-[#0B0A0D]/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1080px] items-center justify-between gap-4 px-5 py-4 sm:px-8 lg:px-10">
          <div className="flex items-baseline gap-3">
            <h1 className="text-xl font-semibold leading-none tracking-[-0.025em] text-[#FFFFFF]">
              Brief
              <span className="font-serif italic font-normal text-[#FF6A1A]">
                Ready
              </span>
            </h1>
            <span className="hidden font-mono text-[11px] uppercase tracking-[0.16em] text-[#B9B3B0]/80 sm:inline">
              Workspace
            </span>
          </div>

          <nav
            aria-label="Workspace actions"
            className="flex items-center gap-5 sm:gap-7"
          >
            <TransitionLink
              href="/"
              className="rounded-sm text-xs font-medium text-[#B9B3B0] transition-colors hover:text-[#FFFFFF] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
            >
              ← Overview
            </TransitionLink>

            <button
              type="button"
              onClick={clearSession}
              disabled={isLoading || !hasSessionContent}
              className="rounded-sm text-xs font-medium text-[#B9B3B0] transition-colors hover:text-[#FFFFFF] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-35"
            >
              New Brief
            </button>
          </nav>
        </div>
      </header>

      <div className="relative z-10 mx-auto max-w-[1080px] px-5 pb-20 pt-8 sm:px-8 sm:pt-12 lg:px-10">
        {/* Open-Space Editorial Prompt Area */}
        <section
          aria-labelledby="prompt-heading"
          className="w-full"
        >
          {/* Understated Horizontal Human Review Notice */}
          <p className="flex items-start gap-2.5 text-xs leading-relaxed text-[#B9B3B0]/85">
            <span
              aria-hidden="true"
              className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#E5531B]"
            />
            <span>
              <strong className="font-medium text-[#FFFFFF]">
                Human review required:
              </strong>{" "}
              AI findings and draft briefs are decision aids — verify quotes and
              client clarifications before agreeing to scope.
            </span>
          </p>

          <div className="mt-10 sm:mt-14">
            <h2
              id="prompt-heading"
              className="font-serif text-[clamp(2.6rem,5.1vw,3.88rem)] leading-[1.05] tracking-[-0.015em] text-[#FFFFFF]"
            >
              What are we{" "}
              <span className="italic text-[#FF6A1A]">building?</span>
            </h2>
            <p className="mt-4 max-w-3xl text-[15px] leading-relaxed text-[#B9B3B0] sm:text-base">
              Paste a raw project request from email, chat, or meeting notes to
              extract evidence-backed requirements and surface open questions.
            </p>
          </div>

          <div className="mt-8 border-b border-white/[0.14] pb-3 transition-colors focus-within:border-[#E5531B]">
            <label htmlFor="project-request" className="sr-only">
              Raw Client Project Request
            </label>
            <textarea
              id="project-request"
              rows={7}
              maxLength={MAX_INPUT_CHARS}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Describe the client's project, goals, features, constraints, timeline, or paste their message directly..."
              className="w-full resize-y rounded-xs border-0 bg-transparent p-0 text-[16px] leading-[1.7] text-[#FFFFFF] placeholder:text-[#78726E] outline-none focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
            />
          </div>

          {/* Discreet Prompt Actions & Metadata */}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
              <span
                className={`font-mono text-xs tabular-nums ${nearCharLimit
                  ? "font-medium text-[#FF6A1A]"
                  : "text-[#B9B3B0]/80"
                  }`}
              >
                {text.length} / {MAX_INPUT_CHARS} chars
              </span>

              <span aria-hidden="true" className="text-white/20">
                ·
              </span>

              <button
                type="button"
                onClick={loadSampleRequest}
                disabled={isLoading}
                className="rounded-sm text-xs font-medium text-[#B9B3B0] underline decoration-white/25 underline-offset-4 transition-colors hover:text-[#FF6A1A] hover:decoration-[#FF6A1A] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-40"
              >
                Load Sample Request
              </button>

              <span aria-hidden="true" className="hidden text-white/20 sm:inline">
                ·
              </span>

              <span className="hidden font-mono text-[11px] text-[#B9B3B0]/70 sm:inline">
                In-memory only
              </span>
            </div>

            <button
              type="button"
              onClick={() => runAnalysis(false)}
              disabled={isLoading || !text.trim()}
              className="inline-flex items-center gap-2 rounded-full bg-[#E5531B] px-6 py-2.5 text-sm font-medium text-white shadow-[0_8px_24px_rgba(229,83,27,0.28)] transition-all hover:bg-[#FF6A1A] hover:shadow-[0_10px_28px_rgba(255,106,26,0.36)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-35 disabled:shadow-none"
            >
              <span>{isLoading ? "Analyzing..." : "Analyze Request"}</span>
            </button>
          </div>

          {hasUnanalyzedEdits && (
            <p className="mt-3 font-mono text-[11px] text-[#FF6A1A]">
              Request edited since last run — existing evidence highlights
              remain anchored to the analyzed snapshot until you re-analyze.
            </p>
          )}

          {/* Honest Indeterminate Loading Indicator */}
          {isLoading && (
            <div
              role="status"
              aria-live="polite"
              className="workspace-enter mt-8 border-t border-white/[0.1] pt-5"
            >
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-medium text-[#FFFFFF]">
                  Analyzing requirements and verifying verbatim quotes…
                </p>
                <span className="font-mono text-[11px] uppercase tracking-[0.16em] text-[#FF6A1A]">
                  Running
                </span>
              </div>
              <div
                aria-hidden="true"
                className="mt-3 h-[2px] w-full overflow-hidden rounded-full bg-white/10"
              >
                <div className="workspace-progress-bar h-full rounded-full bg-gradient-to-r from-[#FF6A1A] to-[#E5531B]" />
              </div>
            </div>
          )}

          {/* Accessible Error Banner */}
          {error && (
            <div
              role="alert"
              className="workspace-enter mt-6 border-l-2 border-rose-400 bg-rose-950/30 py-2.5 pl-4 pr-3 text-sm text-rose-200"
            >
              <strong className="font-semibold text-white">Analysis error:</strong>{" "}
              {error}
            </div>
          )}
        </section>

        {/* Analysis Output */}
        {result && (
          <div className="workspace-enter mt-16 space-y-12">
            {/* Editorial Classification Strip */}
            <section
              aria-labelledby="classification-heading"
              className="border-y border-white/[0.1] py-6"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-6">
                <div>
                  <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-[#FF6A1A]">
                    Classification Summary
                  </span>
                  <h3
                    id="classification-heading"
                    className="mt-1 font-serif text-2xl leading-tight text-[#FFFFFF]"
                  >
                    Detected Scope Profile
                  </h3>
                </div>

                <div className="flex flex-wrap items-center gap-6 sm:gap-8">
                  <div>
                    <span className="block font-mono text-[11px] uppercase tracking-[0.14em] text-[#B9B3B0]">
                      Project Type
                    </span>
                    <span className="mt-1 block text-base font-semibold text-[#FFFFFF]">
                      {result.project_type ?? "Undetermined"}
                    </span>
                  </div>

                  <div className="h-7 w-px bg-white/15" aria-hidden="true" />

                  <div>
                    <span className="block font-mono text-[11px] uppercase tracking-[0.14em] text-[#B9B3B0]">
                      Confidence
                    </span>
                    <span className="mt-1 block font-mono text-base font-semibold tabular-nums text-[#FFFFFF]">
                      {Math.round(result.classification_confidence * 100)}%
                    </span>
                  </div>
                </div>
              </div>

              {uniqueWarnings.length > 0 && (
                <div className="mt-5 border-l-2 border-amber-400/75 pl-4 text-xs leading-relaxed text-amber-200/90">
                  <strong className="font-mono text-[11px] uppercase tracking-[0.14em] text-amber-300">
                    Pipeline Warnings
                  </strong>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4">
                    {uniqueWarnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>

            {/* Findings & Clarification Questions */}
            <div className="grid grid-cols-1 gap-10 lg:grid-cols-12 lg:gap-12">
              <div className="min-w-0 lg:col-span-7">
                <FindingsPanel
                  findings={result.findings}
                  originalText={analyzedText}
                  onUpdateFinding={updateFinding}
                  onDismissFinding={dismissFinding}
                />
              </div>
              <div className="min-w-0 space-y-6 lg:col-span-5">
                <QuestionsPanel
                  questions={result.questions}
                  clientAnswers={clientAnswers}
                  onAnswerChange={setClientAnswer}
                  onRerunAnalysis={() => runAnalysis(true)}
                  isLoading={isLoading}
                />
              </div>
            </div>

            {/* Editable Draft Brief (internal component deferred to Phase 2C) */}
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
