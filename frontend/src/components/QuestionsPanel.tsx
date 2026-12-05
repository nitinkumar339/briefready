"use client";

import { useState } from "react";
import type { Question } from "@/types/analysis";

interface QuestionsPanelProps {
  questions: Question[];
  clientAnswers: Record<string, string>;
  onAnswerChange: (parameterId: string, value: string) => void;
  onRerunAnalysis: () => void;
  isLoading: boolean;
}

export function QuestionsPanel({
  questions,
  clientAnswers,
  onAnswerChange,
  onRerunAnalysis,
  isLoading,
}: QuestionsPanelProps) {
  const [copied, setCopied] = useState(false);

  const handleCopyQuestions = async () => {
    const text = questions
      .map((q, i) => `${i + 1}. [${q.priority}] (${q.parameter_id}) ${q.text}`)
      .join("\n");
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Client Clarification Questions
          </h2>
          <p className="text-xs text-slate-500">
            Copy questions to ask your client, or paste client answers below to re-run validation.
          </p>
        </div>
        <button
          type="button"
          onClick={handleCopyQuestions}
          disabled={questions.length === 0}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          {copied ? "Copied!" : "Copy Questions"}
        </button>
      </div>

      {questions.length === 0 ? (
        <p className="mt-3 text-xs text-slate-500">No open clarification questions.</p>
      ) : (
        <div className="mt-4 space-y-3">
          {questions.map((q, idx) => (
            <div key={`${q.parameter_id}-${idx}`} className="rounded-md border border-slate-200 p-3">
              <div className="flex items-center gap-2">
                <span className="rounded bg-slate-900 px-2 py-0.5 text-[11px] font-medium text-white">
                  {q.priority}
                </span>
                <span className="font-mono text-[11px] text-slate-500">{q.parameter_id}</span>
              </div>
              <p className="mt-1.5 text-sm text-slate-900">{q.text}</p>
              <input
                type="text"
                value={clientAnswers[q.parameter_id] ?? ""}
                onChange={(e) => onAnswerChange(q.parameter_id, e.target.value)}
                placeholder="Paste client's answer here to re-run analysis..."
                className="mt-2 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none"
              />
            </div>
          ))}
        </div>
      )}

      <div className="mt-4 flex justify-end">
        <button
          type="button"
          onClick={onRerunAnalysis}
          disabled={isLoading}
          className="rounded-md bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {isLoading ? "Re-analyzing..." : "Re-run Analysis with Client Answers"}
        </button>
      </div>
    </section>
  );
}
