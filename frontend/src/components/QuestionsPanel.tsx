"use client";

import { useEffect, useRef, useState } from "react";
import {
  PARAMETER_GUIDANCE,
  PRIORITY_LABELS,
  getParameterTitle,
} from "@/lib/plainLanguage";
import { ADDITIVE_ANSWER_PARAMETERS } from "@/lib/workspaceSync";
import {
  MAX_CLIENT_ANSWER_CHARS,
  type ClientAnswer,
  type Question,
} from "@/types/analysis";

interface QuestionsPanelProps {
  questions: Question[];
  clientAnswers: Record<string, string>;
  submittedAnswers?: ClientAnswer[];
  onAnswerChange: (parameterId: string, value: string) => void;
  onRetractAnswer?: (answerId: string) => void;
  onRerunAnalysis: () => void;
  isLoading: boolean;
}

const PRIORITY_STYLES: Record<string, string> = {
  Blocker: "border-rose-400/25 bg-rose-500/10 text-rose-300",
  Important: "border-sky-400/25 bg-sky-500/10 text-sky-300",
  Optional: "border-white/10 bg-white/[0.05] text-[#B9B3B0]",
};

export function QuestionsPanel({
  questions,
  clientAnswers,
  submittedAnswers = [],
  onAnswerChange,
  onRetractAnswer,
  onRerunAnalysis,
  isLoading,
}: QuestionsPanelProps) {
  const [copyStatus, setCopyStatus] = useState<"idle" | "copied" | "error">(
    "idle"
  );
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const answeredCount = questions.filter((q) => {
    const hasDraft = Boolean(clientAnswers[q.parameter_id]?.trim());
    const hasSubmitted = submittedAnswers.some(
      (a) => a.parameter_id === q.parameter_id
    );
    return hasDraft || hasSubmitted;
  }).length;

  const handleCopyQuestions = async () => {
    if (copyTimerRef.current !== null) {
      window.clearTimeout(copyTimerRef.current);
      copyTimerRef.current = null;
    }

    const text = questions
      .map(
        (q, i) =>
          `${i + 1}. [${PRIORITY_LABELS[q.priority] ?? q.priority}] ${getParameterTitle(q.parameter_id)}: ${q.text}`
      )
      .join("\n");

    let resetDelayMs = 2000;
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error("Clipboard unavailable");
      }
      await navigator.clipboard.writeText(text);
      setCopyStatus("copied");
    } catch {
      setCopyStatus("error");
      resetDelayMs = 5000;
    }

    copyTimerRef.current = window.setTimeout(() => {
      setCopyStatus("idle");
      copyTimerRef.current = null;
    }, resetDelayMs);
  };

  return (
    <section aria-labelledby="questions-heading" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-white/[0.08] pb-3">
        <div>
          <h2
            id="questions-heading"
            className="font-serif text-2xl leading-tight tracking-[-0.01em] text-[#FFFFFF]"
          >
            Clarification Questions
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-[#B9B3B0]">
            Answer only what you know right now—we&apos;ll update your project
            brief with each answer.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {questions.length > 0 && (
            <span className="rounded-full border border-white/12 bg-white/[0.04] px-2.5 py-0.5 font-mono text-[11px] tabular-nums text-[#E6E0DC]">
              {answeredCount} of {questions.length} questions answered
            </span>
          )}
          <button
            type="button"
            onClick={handleCopyQuestions}
            disabled={questions.length === 0}
            className={`text-xs font-medium underline underline-offset-4 transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-40 ${
              copyStatus === "error"
                ? "text-rose-300 decoration-rose-300/60"
                : copyStatus === "copied"
                  ? "text-[#FF6A1A] decoration-[#FF6A1A]"
                  : "text-[#B9B3B0] decoration-white/25 hover:text-[#FF6A1A] hover:decoration-[#FF6A1A]"
            }`}
          >
            {copyStatus === "copied"
              ? "Copied!"
              : copyStatus === "error"
                ? "Copy failed"
                : "Copy Questions"}
          </button>

          <span role="status" aria-live="polite" className="sr-only">
            {copyStatus === "copied"
              ? "Clarification questions copied to clipboard."
              : copyStatus === "error"
                ? "Failed to copy clarification questions to clipboard."
                : ""}
          </span>
        </div>
      </div>

      {copyStatus === "error" && (
        <p className="text-xs text-rose-300">
          Clipboard access failed. Select and copy the questions manually.
        </p>
      )}

      {submittedAnswers.length > 0 && (
        <div className="rounded-lg border border-white/[0.08] bg-white/[0.02] p-3">
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#B9B3B0]">
            Submitted Answers ({submittedAnswers.length})
          </span>
          <ul className="mt-2 flex flex-wrap gap-2">
            {submittedAnswers.map((ans) => (
              <li
                key={ans.answer_id}
                className="inline-flex max-w-full items-center gap-2 rounded-full border border-white/[0.12] bg-[#141318] px-3 py-1 text-[11px] text-[#E6E0DC]"
              >
                <span className="font-medium text-[#FF6A1A]">
                  {getParameterTitle(ans.parameter_id)}:
                </span>
                <span className="max-w-[180px] truncate">{ans.text}</span>
                {onRetractAnswer && (
                  <button
                    type="button"
                    disabled={isLoading}
                    onClick={() => onRetractAnswer(ans.answer_id)}
                    aria-label={`Remove answer for ${getParameterTitle(ans.parameter_id)}`}
                    className="ml-0.5 rounded-full px-1 text-[#B9B3B0] transition-colors hover:text-rose-300 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    ×
                  </button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {questions.length === 0 ? (
        <p className="pt-1 text-xs text-[#B9B3B0]/70">
          No open clarification questions remain.
        </p>
      ) : (
        <div className="divide-y divide-white/[0.08]">
          {questions.map((q, idx) => {
            const inputId = `clarification-answer-${q.parameter_id}-${idx}`;
            const guidance = PARAMETER_GUIDANCE[q.parameter_id];
            const title = getParameterTitle(q.parameter_id);
            const draftValue = clientAnswers[q.parameter_id] ?? "";
            const hasDraft = Boolean(draftValue.trim());
            const hasSubmitted = submittedAnswers.some(
              (a) => a.parameter_id === q.parameter_id
            );
            const isAnswered = hasDraft || hasSubmitted;
            const importanceLabel = PRIORITY_LABELS[q.priority] ?? q.priority;

            const placeholderText = hasSubmitted
              ? ADDITIVE_ANSWER_PARAMETERS.has(q.parameter_id)
                ? "Add another detail if needed..."
                : "Enter a new answer to update your previous one..."
              : guidance?.example
                ? `Example: ${guidance.example}`
                : "Type your answer here...";

            return (
              <div
                key={`${q.parameter_id}-${idx}`}
                className="min-w-0 py-4 first:pt-2 last:pb-2"
              >
                <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded border px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-[0.06em] ${PRIORITY_STYLES[q.priority] ?? PRIORITY_STYLES.Optional}`}
                    >
                      {importanceLabel}
                    </span>
                    <span className="text-xs font-medium text-[#B9B3B0]">
                      {title}
                    </span>
                  </div>
                  <span
                    className={`font-mono text-[10px] uppercase tracking-[0.08em] ${
                      isAnswered ? "text-emerald-300" : "text-[#FF6A1A]"
                    }`}
                  >
                    {hasDraft
                      ? "Ready"
                      : hasSubmitted
                        ? "Answered"
                        : "Needs answer"}
                  </span>
                </div>

                <label
                  htmlFor={inputId}
                  className="mt-2 block cursor-pointer text-sm leading-relaxed text-[#FFFFFF] wrap-anywhere"
                >
                  {q.text}
                </label>

                {guidance?.whyItMatters && (
                  <p className="mt-1 text-xs leading-relaxed text-[#B9B3B0]/80">
                    Why we ask: {guidance.whyItMatters}
                  </p>
                )}

                {guidance?.multiline ? (
                  <textarea
                    id={inputId}
                    rows={2}
                    maxLength={MAX_CLIENT_ANSWER_CHARS}
                    value={draftValue}
                    onChange={(e) => onAnswerChange(q.parameter_id, e.target.value)}
                    placeholder={placeholderText}
                    className="mt-2 w-full resize-y rounded-xs border-0 border-b border-white/[0.14] bg-transparent py-1.5 text-xs text-[#FFFFFF] placeholder:text-[#78726E] outline-none transition-colors focus:border-[#E5531B]"
                  />
                ) : (
                  <input
                    id={inputId}
                    type="text"
                    maxLength={MAX_CLIENT_ANSWER_CHARS}
                    value={draftValue}
                    onChange={(e) => onAnswerChange(q.parameter_id, e.target.value)}
                    placeholder={placeholderText}
                    className="mt-2 w-full rounded-xs border-0 border-b border-white/[0.14] bg-transparent py-1.5 text-xs text-[#FFFFFF] placeholder:text-[#78726E] outline-none transition-colors focus:border-[#E5531B]"
                  />
                )}
              </div>
            );
          })}
        </div>
      )}

      <div className="flex justify-end border-t border-white/[0.08] pt-5">
        <button
          type="button"
          onClick={onRerunAnalysis}
          disabled={isLoading || questions.length === 0}
          className="rounded-full bg-[#E5531B] px-5 py-2.5 text-xs font-medium text-white shadow-[0_6px_18px_rgba(229,83,27,0.24)] transition-all hover:bg-[#FF6A1A] hover:shadow-[0_8px_22px_rgba(255,106,26,0.32)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-40 disabled:shadow-none"
        >
          {isLoading ? "Updating Brief..." : "Submit Answers"}
        </button>
      </div>
    </section>
  );
}
