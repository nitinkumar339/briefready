"use client";

import { useEffect, useRef, useState } from "react";
import { exportBrief } from "@/lib/api";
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

const STRING_FIELDS: { key: StringFieldKey; label: string }[] = [
  { key: "project_type", label: "Project Type" },
  { key: "project_objective", label: "Project Objective" },
  { key: "target_audience", label: "Target Audience" },
  { key: "website_type", label: "Website Type" },
  { key: "user_authentication", label: "User Authentication" },
  { key: "payment_gateway", label: "Payment Gateway" },
  { key: "design_direction", label: "Design Direction" },
  { key: "responsive_requirements", label: "Responsive Requirements" },
  { key: "content_responsibility", label: "Content Responsibility" },
  { key: "technology_constraints", label: "Technology Constraints" },
  { key: "hosting_and_deployment", label: "Hosting and Deployment" },
  { key: "timeline", label: "Timeline" },
  { key: "budget", label: "Budget" },
  { key: "maintenance", label: "Maintenance" },
];

const LIST_FIELDS: { key: ListFieldKey; label: string }[] = [
  { key: "pages_and_scope", label: "Pages and Scope (comma-separated)" },
  { key: "features", label: "Features (comma-separated)" },
  { key: "integrations", label: "Integrations (comma-separated)" },
];

function parseCommaList(raw: string): string[] {
  const items = raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  return items.length > 0 ? items : [TO_BE_CONFIRMED];
}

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

  // Discard stale input buffers automatically whenever a fresh `brief` arrives externally
  const activeValues =
    draftState && draftState.ownerBrief === brief ? draftState.values : {};

  const getStringDisplayValue = (key: StringFieldKey): string => {
    if (key in activeValues && activeValues[key] !== undefined) {
      return activeValues[key] as string;
    }
    return String(brief[key] ?? TO_BE_CONFIRMED);
  };

  const getListDisplayValue = (key: ListFieldKey): string => {
    if (key in activeValues && activeValues[key] !== undefined) {
      return activeValues[key] as string;
    }
    return brief[key].join(", ");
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
    const parsedItems = parseCommaList(rawValue);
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
    const parsedItems = parseCommaList(rawValue);
    const nextValues = { ...activeValues };
    delete nextValues[key];

    const currentJoined = brief[key].join(", ");
    const nextJoined = parsedItems.join(", ");

    if (currentJoined !== nextJoined) {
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
            Structured Output
          </span>
          <div className="mt-1.5 flex flex-wrap items-center gap-3">
            <h2
              id="draft-brief-heading"
              className="font-serif text-3xl leading-tight tracking-[-0.01em] text-[#FFFFFF]"
            >
              Editable Draft Project Brief
            </h2>
            <span className="rounded-full border border-amber-400/30 bg-amber-500/12 px-3 py-0.5 font-mono text-[11px] font-medium text-amber-300">
              {brief.draft_notice || "Draft, not agreed"}
            </span>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-[#B9B3B0]">
            Fields marked in amber remain{" "}
            <span className="text-amber-200">{TO_BE_CONFIRMED}</span> until
            verified or updated directly below.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Format selector */}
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

      {/* Live export / clipboard status feedback */}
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

      <div className="mt-4 grid grid-cols-1 gap-x-10 gap-y-6 md:grid-cols-2">
        {STRING_FIELDS.map(({ key, label }) => {
          const inputId = `draft-brief-${key}`;
          const val = getStringDisplayValue(key);
          const isUnresolved =
            (brief[key] ?? TO_BE_CONFIRMED) === TO_BE_CONFIRMED &&
            val.trim() === TO_BE_CONFIRMED;

          return (
            <div key={key} className="min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label
                  htmlFor={inputId}
                  className="block font-mono text-[11px] uppercase tracking-[0.12em] text-[#B9B3B0] wrap-anywhere"
                >
                  {label}
                </label>
                {isUnresolved && (
                  <span className="font-mono text-[10px] text-amber-300/80">
                    Unresolved
                  </span>
                )}
              </div>
              <input
                id={inputId}
                type="text"
                value={val}
                onChange={(e) => handleStringChange(key, e.target.value)}
                onBlur={() => handleStringBlur(key)}
                placeholder={TO_BE_CONFIRMED}
                className={`mt-1.5 w-full rounded-xs border-0 border-b bg-transparent py-2 text-sm outline-none transition-colors placeholder:text-[#78726E] focus:border-[#E5531B] focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] ${
                  isUnresolved
                    ? "border-amber-400/40 text-amber-200/90"
                    : "border-white/[0.14] text-[#FFFFFF]"
                }`}
              />
            </div>
          );
        })}

        {LIST_FIELDS.map(({ key, label }) => {
          const inputId = `draft-brief-${key}`;
          const val = getListDisplayValue(key);
          const isUnresolved =
            brief[key].length === 1 &&
            brief[key][0] === TO_BE_CONFIRMED &&
            val.trim() === TO_BE_CONFIRMED;

          return (
            <div key={key} className="min-w-0 md:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label
                  htmlFor={inputId}
                  className="block font-mono text-[11px] uppercase tracking-[0.12em] text-[#B9B3B0] wrap-anywhere"
                >
                  {label}
                </label>
                {isUnresolved && (
                  <span className="font-mono text-[10px] text-amber-300/80">
                    Unresolved
                  </span>
                )}
              </div>
              <input
                id={inputId}
                type="text"
                value={val}
                onChange={(e) => handleListChange(key, e.target.value)}
                onBlur={() => handleListBlur(key)}
                placeholder="Comma-separated items..."
                className={`mt-1.5 w-full rounded-xs border-0 border-b bg-transparent py-2 text-sm outline-none transition-colors placeholder:text-[#78726E] focus:border-[#E5531B] focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] ${
                  isUnresolved
                    ? "border-amber-400/40 text-amber-200/90"
                    : "border-white/[0.14] text-[#FFFFFF]"
                }`}
              />
            </div>
          );
        })}
      </div>
    </section>
  );
}
