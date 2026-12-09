"use client";

import { useEffect, useRef, useState } from "react";
import { exportBrief } from "@/lib/api";
import {
  formatListItemsForEditing,
  parseLineList,
} from "@/lib/briefListUtils";
import { PRIORITY_LABELS, getParameterTitle } from "@/lib/plainLanguage";
import { TO_BE_CONFIRMED, type ProjectBrief, type Question } from "@/types/analysis";

interface DraftBriefEditorProps {
  brief: ProjectBrief;
  questions: Question[];
  onChange: (updated: ProjectBrief) => void;
}

type StringFieldKey =
  | "project_type"
  | "project_objective"
  | "target_audience"
  | "website_type"
  | "user_authentication"
  | "payment_gateway"
  | "design_direction"
  | "responsive_requirements"
  | "content_responsibility"
  | "technology_constraints"
  | "hosting_and_deployment"
  | "timeline"
  | "budget"
  | "maintenance";

type ListFieldKey = "pages_and_scope" | "features" | "integrations";
type AnyFieldKey = StringFieldKey | ListFieldKey;
type ExportFormat = "markdown" | "plain";

interface DraftBufferState {
  ownerBrief: ProjectBrief;
  values: Partial<Record<AnyFieldKey, string>>;
}

interface FeedbackState {
  kind: "success" | "error";
  message: string;
}

interface BriefFieldConfig {
  key: AnyFieldKey;
  label: string;
  kind: "string" | "list";
}

interface BriefSectionConfig {
  id: string;
  title: string;
  fields: BriefFieldConfig[];
}

const BRIEF_SECTIONS: BriefSectionConfig[] = [
  {
    id: "overview",
    title: "Project Overview",
    fields: [
      { key: "project_type", label: "Project Type", kind: "string" },
      { key: "website_type", label: "Website Type", kind: "string" },
    ],
  },
  {
    id: "objectives",
    title: "Objectives",
    fields: [
      { key: "project_objective", label: "Primary Project Goal", kind: "string" },
    ],
  },
  {
    id: "audience",
    title: "Target Audience",
    fields: [
      { key: "target_audience", label: "Who This Is Built For", kind: "string" },
    ],
  },
  {
    id: "features",
    title: "Features and Requirements",
    fields: [
      {
        key: "features",
        label: "Core Features (one per line)",
        kind: "list",
      },
      { key: "user_authentication", label: "User Accounts & Login", kind: "string" },
      { key: "payment_gateway", label: "Online Payments", kind: "string" },
      {
        key: "integrations",
        label: "Third-Party Integrations (one per line)",
        kind: "list",
      },
    ],
  },
  {
    id: "scope",
    title: "Pages and Scope",
    fields: [
      {
        key: "pages_and_scope",
        label: "Pages & Screens (one per line)",
        kind: "list",
      },
      {
        key: "content_responsibility",
        label: "Content & Copy Responsibility",
        kind: "string",
      },
    ],
  },
  {
    id: "design",
    title: "Design Expectations",
    fields: [
      { key: "design_direction", label: "Visual Direction", kind: "string" },
      {
        key: "responsive_requirements",
        label: "Device & Mobile Support",
        kind: "string",
      },
    ],
  },
  {
    id: "technical",
    title: "Technical Requirements",
    fields: [
      {
        key: "technology_constraints",
        label: "Technology Preferences",
        kind: "string",
      },
      {
        key: "hosting_and_deployment",
        label: "Hosting & Launch Setup",
        kind: "string",
      },
      { key: "maintenance", label: "Ongoing Maintenance", kind: "string" },
    ],
  },
  {
    id: "budget-timeline",
    title: "Budget and Timeline",
    fields: [
      { key: "budget", label: "Estimated Budget", kind: "string" },
      { key: "timeline", label: "Target Timeline", kind: "string" },
    ],
  },
];

export function DraftBriefEditor({
  brief,
  questions,
  onChange,
}: DraftBriefEditorProps) {
  const [draftState, setDraftState] = useState<DraftBufferState | null>(null);
  const [format, setFormat] = useState<ExportFormat>("markdown");
  const [pendingAction, setPendingAction] = useState<"copy" | "download" | null>(
    null
  );
  const [feedback, setFeedback] = useState<FeedbackState | null>(null);
  const feedbackTimerRef = useRef<number | null>(null);
  const pendingActionRef = useRef<"copy" | "download" | null>(null);

  useEffect(() => {
    return () => {
      if (feedbackTimerRef.current !== null) {
        window.clearTimeout(feedbackTimerRef.current);
      }
    };
  }, []);

  const showFeedback = (next: FeedbackState) => {
    if (feedbackTimerRef.current !== null) {
      window.clearTimeout(feedbackTimerRef.current);
      feedbackTimerRef.current = null;
    }
    setFeedback(next);
    const delayMs = next.kind === "error" ? 5000 : 2000;
    feedbackTimerRef.current = window.setTimeout(() => {
      setFeedback(null);
      feedbackTimerRef.current = null;
    }, delayMs);
  };

  const activeValues =
    draftState && draftState.ownerBrief === brief ? draftState.values : {};

  const getStringDisplayValue = (key: StringFieldKey): string => {
    if (key in activeValues && activeValues[key] !== undefined) {
      return activeValues[key] as string;
    }
    const raw = String(brief[key] ?? TO_BE_CONFIRMED);
    return raw === TO_BE_CONFIRMED ? "" : raw;
  };

  const getListDisplayValue = (key: ListFieldKey): string => {
    if (key in activeValues && activeValues[key] !== undefined) {
      return activeValues[key] as string;
    }
    const serialized = formatListItemsForEditing(brief[key]);
    return serialized === TO_BE_CONFIRMED ? "" : serialized;
  };

  const handleStringChange = (key: StringFieldKey, rawValue: string) => {
    const normalized = rawValue.trim() ? rawValue : TO_BE_CONFIRMED;
    const nextBrief: ProjectBrief = { ...brief, [key]: normalized };
    setDraftState({
      ownerBrief: nextBrief,
      values: { ...activeValues, [key]: rawValue },
    });
    onChange(nextBrief);
  };

  const handleStringBlur = (key: StringFieldKey) => {
    if (!(key in activeValues)) return;
    const rawValue = activeValues[key] ?? "";
    const normalized = rawValue.trim() || TO_BE_CONFIRMED;
    const nextValues = { ...activeValues };
    delete nextValues[key];

    if (brief[key] !== normalized) {
      const nextBrief: ProjectBrief = { ...brief, [key]: normalized };
      setDraftState({ ownerBrief: nextBrief, values: nextValues });
      onChange(nextBrief);
    } else {
      setDraftState({ ownerBrief: brief, values: nextValues });
    }
  };

  const handleListChange = (key: ListFieldKey, rawValue: string) => {
    const parsedItems = parseLineList(rawValue);
    const nextBrief: ProjectBrief = { ...brief, [key]: parsedItems };
    setDraftState({
      ownerBrief: nextBrief,
      values: { ...activeValues, [key]: rawValue },
    });
    onChange(nextBrief);
  };

  const handleListBlur = (key: ListFieldKey) => {
    if (!(key in activeValues)) return;
    const rawValue = activeValues[key] ?? "";
    const parsedItems = parseLineList(rawValue);
    const nextValues = { ...activeValues };
    delete nextValues[key];

    const currentSerialized = formatListItemsForEditing(brief[key]);
    const nextSerialized = formatListItemsForEditing(parsedItems);

    if (currentSerialized !== nextSerialized) {
      const nextBrief: ProjectBrief = { ...brief, [key]: parsedItems };
      setDraftState({ ownerBrief: nextBrief, values: nextValues });
      onChange(nextBrief);
    } else {
      setDraftState({ ownerBrief: brief, values: nextValues });
    }
  };

  const handleCopyBrief = async () => {
    if (pendingActionRef.current !== null || pendingAction !== null) return;
    pendingActionRef.current = "copy";
    setPendingAction("copy");

    try {
      const exported = await exportBrief({
        brief,
        questions,
        format,
      });

      if (!navigator.clipboard?.writeText) {
        throw new Error(
          "Clipboard access unavailable. Use Download to save the brief instead."
        );
      }
      await navigator.clipboard.writeText(exported.formatted_text);
      showFeedback({
        kind: "success",
        message:
          format === "plain"
            ? "Copied Plain Text brief to clipboard."
            : "Copied Markdown brief to clipboard.",
      });
    } catch (err) {
      showFeedback({
        kind: "error",
        message:
          err instanceof Error
            ? err.message
            : "Failed to copy brief to clipboard.",
      });
    } finally {
      pendingActionRef.current = null;
      setPendingAction(null);
    }
  };

  const handleDownloadBrief = async () => {
    if (pendingActionRef.current !== null || pendingAction !== null) return;
    pendingActionRef.current = "download";
    setPendingAction("download");

    try {
      const exported = await exportBrief({
        brief,
        questions,
        format,
      });

      const ext = exported.format === "plain" ? "txt" : "md";
      const mimeType =
        exported.format === "plain"
          ? "text/plain;charset=utf-8"
          : "text/markdown;charset=utf-8";

      const blob = new Blob([exported.formatted_text], { type: mimeType });
      const objectUrl = URL.createObjectURL(blob);
      try {
        const anchor = document.createElement("a");
        anchor.href = objectUrl;
        anchor.download = `briefready-project-brief.${ext}`;
        anchor.style.display = "none";
        document.body.appendChild(anchor);
        anchor.click();
        document.body.removeChild(anchor);
      } finally {
        window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
      }

      showFeedback({
        kind: "success",
        message: `Downloaded briefready-project-brief.${ext}.`,
      });
    } catch (err) {
      showFeedback({
        kind: "error",
        message:
          err instanceof Error
            ? err.message
            : "Failed to export brief for download.",
      });
    } finally {
      pendingActionRef.current = null;
      setPendingAction(null);
    }
  };

  const fileExtLabel = format === "plain" ? ".txt" : ".md";

  return (
    <section
      aria-labelledby="draft-brief-heading"
      className="min-w-0 border-t border-white/[0.1] pt-10"
    >
      <div className="flex flex-wrap items-start justify-between gap-5 border-b border-white/[0.08] pb-6">
        <div className="min-w-0">
          <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-[#FF6A1A]">
            Project Brief Document
          </span>
          <div className="mt-1.5 flex flex-wrap items-center gap-3">
            <h2
              id="draft-brief-heading"
              className="font-serif text-3xl leading-tight tracking-[-0.01em] text-[#FFFFFF]"
            >
              Final Project Brief
            </h2>
            <span className="rounded-full border border-amber-400/30 bg-amber-500/12 px-3 py-0.5 font-mono text-[11px] font-medium text-amber-300">
              {brief.draft_notice || "Draft, not agreed"}
            </span>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-[#B9B3B0]">
            Only confirmed details and your direct edits appear here. Click any
            field below to update it directly.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div
            role="group"
            aria-label="Export format"
            className="inline-flex items-center rounded-full border border-white/[0.14] bg-white/[0.03] p-0.5"
          >
            <button
              type="button"
              aria-pressed={format === "markdown"}
              onClick={() => setFormat("markdown")}
              className={`rounded-full px-3 py-1 font-mono text-[11px] transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] ${
                format === "markdown"
                  ? "bg-white/[0.12] font-medium text-[#FFFFFF]"
                  : "text-[#B9B3B0] hover:text-[#FFFFFF]"
              }`}
            >
              Markdown
            </button>
            <button
              type="button"
              aria-pressed={format === "plain"}
              onClick={() => setFormat("plain")}
              className={`rounded-full px-3 py-1 font-mono text-[11px] transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] ${
                format === "plain"
                  ? "bg-white/[0.12] font-medium text-[#FFFFFF]"
                  : "text-[#B9B3B0] hover:text-[#FFFFFF]"
              }`}
            >
              Plain Text
            </button>
          </div>

          <button
            type="button"
            onClick={handleDownloadBrief}
            disabled={pendingAction !== null}
            className="rounded-full border border-white/[0.16] bg-white/[0.03] px-4 py-2 text-xs font-medium text-[#FFFFFF] transition-colors hover:border-[#FF6A1A]/70 hover:text-[#FF6A1A] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-40"
          >
            {pendingAction === "download"
              ? "Downloading..."
              : `Download ${fileExtLabel}`}
          </button>

          <button
            type="button"
            onClick={handleCopyBrief}
            disabled={pendingAction !== null}
            className="rounded-full bg-[#E5531B] px-5 py-2 text-xs font-medium text-white shadow-[0_6px_18px_rgba(229,83,27,0.24)] transition-all hover:bg-[#FF6A1A] hover:shadow-[0_8px_22px_rgba(255,106,26,0.32)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-40 disabled:shadow-none"
          >
            {pendingAction === "copy"
              ? "Copying..."
              : feedback?.kind === "success" &&
                  feedback.message.startsWith("Copied")
                ? "Copied Brief!"
                : "Copy Brief"}
          </button>
        </div>
      </div>

      <div role="status" aria-live="polite" className="min-h-[20px] pt-3">
        {feedback && (
          <p
            className={`text-xs wrap-anywhere ${
              feedback.kind === "error"
                ? "text-rose-300"
                : "text-emerald-300"
            }`}
          >
            {feedback.message}
          </p>
        )}
      </div>

      <div className="mt-4 space-y-8">
        {BRIEF_SECTIONS.map((section) => (
          <div
            key={section.id}
            className="border-b border-white/[0.08] pb-7 last:border-b-0"
          >
            <h3 className="font-serif text-xl text-[#FFFFFF]">
              {section.title}
            </h3>

            <div className="mt-4 grid grid-cols-1 gap-x-10 gap-y-6 md:grid-cols-2">
              {section.fields.map((field) => {
                const inputId = `draft-brief-${field.key}`;
                if (field.kind === "string") {
                  const sKey = field.key as StringFieldKey;
                  const val = getStringDisplayValue(sKey);
                  const isUnresolved =
                    (brief[sKey] ?? TO_BE_CONFIRMED) === TO_BE_CONFIRMED &&
                    !val.trim();

                  return (
                    <div key={field.key} className="min-w-0">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <label
                          htmlFor={inputId}
                          className="block font-mono text-[11px] uppercase tracking-[0.12em] text-[#B9B3B0] wrap-anywhere"
                        >
                          {field.label}
                        </label>
                        {isUnresolved && (
                          <span className="font-mono text-[10px] text-amber-300/80">
                            Not provided yet
                          </span>
                        )}
                      </div>
                      <input
                        id={inputId}
                        type="text"
                        value={val}
                        onChange={(e) => handleStringChange(sKey, e.target.value)}
                        onBlur={() => handleStringBlur(sKey)}
                        placeholder="Not provided yet"
                        className={`mt-1.5 w-full rounded-xs border-0 border-b bg-transparent py-2 text-sm text-[#FFFFFF] outline-none transition-colors placeholder:italic placeholder:text-amber-200/55 focus:border-[#E5531B] ${
                          isUnresolved
                            ? "border-amber-400/40"
                            : "border-white/[0.14]"
                        }`}
                      />
                    </div>
                  );
                }

                const lKey = field.key as ListFieldKey;
                const val = getListDisplayValue(lKey);
                const isUnresolved =
                  brief[lKey].length === 1 &&
                  brief[lKey][0] === TO_BE_CONFIRMED &&
                  !val.trim();

                return (
                  <div key={field.key} className="min-w-0 md:col-span-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label
                        htmlFor={inputId}
                        className="block font-mono text-[11px] uppercase tracking-[0.12em] text-[#B9B3B0] wrap-anywhere"
                      >
                        {field.label}
                      </label>
                      {isUnresolved && (
                        <span className="font-mono text-[10px] text-amber-300/80">
                          Not provided yet
                        </span>
                      )}
                    </div>
                    <textarea
                      id={inputId}
                      rows={Math.max(2, Math.min(6, val.split(/\r?\n/).length || 2))}
                      value={val}
                      onChange={(e) => handleListChange(lKey, e.target.value)}
                      onBlur={() => handleListBlur(lKey)}
                      placeholder="Not provided yet — add one item per line"
                      className={`mt-1.5 w-full resize-y rounded-xs border-0 border-b bg-transparent py-2 text-sm leading-relaxed text-[#FFFFFF] outline-none transition-colors placeholder:italic placeholder:text-amber-200/55 focus:border-[#E5531B] ${
                        isUnresolved
                          ? "border-amber-400/40"
                          : "border-white/[0.14]"
                      }`}
                    />
                  </div>
                );
              })}
            </div>
          </div>
        ))}

        <div>
          <h3 className="font-serif text-xl text-[#FFFFFF]">Open Questions</h3>
          {questions.length === 0 ? (
            <p className="mt-2 text-xs text-[#B9B3B0]/75">
              No open questions remaining.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-white/[0.08]">
              {questions.map((q, idx) => (
                <li
                  key={`${q.parameter_id}-${idx}`}
                  className="py-3 text-sm text-[#D8D3D0] first:pt-1"
                >
                  <span className="font-medium text-[#FF6A1A]">
                    {getParameterTitle(q.parameter_id)}
                  </span>{" "}
                  <span className="font-mono text-[11px] text-[#B9B3B0]">
                    ({PRIORITY_LABELS[q.priority] ?? q.priority})
                  </span>
                  : {q.text}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}
