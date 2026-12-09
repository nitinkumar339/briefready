"use client";

import { useState } from "react";
import { EvidenceSnippet } from "@/components/EvidenceSnippet";
import {
  PARAMETER_GUIDANCE,
  PRIORITY_LABELS,
  STATUS_LABELS,
  getParameterTitle,
} from "@/lib/plainLanguage";
import type { Finding, FindingStatus } from "@/types/analysis";

interface FindingsPanelProps {
  findings: Finding[];
  originalText: string;
  answersById?: Record<string, string>;
  onUpdateFinding: (
    index: number,
    updated: Finding,
    manualBriefValue?: string
  ) => void;
  onDismissFinding: (index: number) => void;
}

interface EditDraftState {
  findingsRef: Finding[];
  index: number;
  reason: string;
  status: FindingStatus;
  manualBriefValue: string;
}

const GROUPS: {
  status: FindingStatus;
  title: string;
  description: string;
  emptyText: string;
  badge: string;
}[] = [
  {
    status: "Confirmed",
    title: "What we understood",
    description: "Requirements clearly stated in your description or follow-up answers.",
    emptyText: "No requirements are confirmed yet. Answer the questions to fill in details.",
    badge: "border-emerald-400/30 bg-emerald-500/12 text-emerald-300",
  },
  {
    status: "Unclear",
    title: "What needs clarification",
    description: "Details that are ambiguous, too broad, or need confirmation.",
    emptyText: "Nothing currently needs clarification.",
    badge: "border-amber-400/30 bg-amber-500/12 text-amber-300",
  },
  {
    status: "Missing",
    title: "What is still missing",
    description: "Important project details not provided yet.",
    emptyText: "All tracked project details have been addressed.",
    badge: "border-white/15 bg-white/[0.05] text-[#B9B3B0]",
  },
  {
    status: "Conflict",
    title: "Potential conflicts",
    description: "Requirements that may contradict each other or need a decision.",
    emptyText: "No potential conflicts detected.",
    badge: "border-rose-400/30 bg-rose-500/12 text-rose-300",
  },
];

const PRIORITY_STYLES: Record<string, string> = {
  Blocker: "border-rose-400/25 bg-rose-500/10 text-rose-300",
  Important: "border-sky-400/25 bg-sky-500/10 text-sky-300",
  Optional: "border-white/10 bg-white/[0.05] text-[#B9B3B0]",
};

export function FindingsPanel({
  findings,
  originalText,
  answersById,
  onUpdateFinding,
  onDismissFinding,
}: FindingsPanelProps) {
  const [editState, setEditState] = useState<EditDraftState | null>(null);

  const activeEdit =
    editState && editState.findingsRef === findings ? editState : null;
  const editingIndex = activeEdit ? activeEdit.index : null;

  const startEdit = (idx: number, f: Finding) => {
    setEditState({
      findingsRef: findings,
      index: idx,
      reason: f.reason,
      status: f.status,
      manualBriefValue: "",
    });
  };

  const saveEdit = (idx: number, f: Finding) => {
    if (!activeEdit) return;
    const manualValue =
      activeEdit.status === "Confirmed"
        ? activeEdit.manualBriefValue.trim() || undefined
        : undefined;
    onUpdateFinding(
      idx,
      {
        ...f,
        reason: activeEdit.reason,
        status: activeEdit.status,
      },
      manualValue
    );
    setEditState(null);
  };

  const handleDismiss = (idx: number) => {
    if (activeEdit) {
      setEditState(null);
    }
    onDismissFinding(idx);
  };

  return (
    <section aria-label="Findings" className="space-y-10">
      {GROUPS.map((group) => {
        const items = findings
          .map((finding, index) => ({ finding, index }))
          .filter(({ finding }) => finding.status === group.status);

        return (
          <div key={group.status}>
            <div className="flex items-end justify-between gap-3 border-b border-white/[0.08] pb-3">
              <div>
                <h3 className="font-serif text-2xl leading-tight tracking-[-0.01em] text-[#FFFFFF]">
                  {group.title}
                </h3>
                <p className="mt-1 text-xs text-[#B9B3B0]">{group.description}</p>
              </div>
              <span
                className={`shrink-0 rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium tabular-nums ${group.badge}`}
              >
                {items.length}
              </span>
            </div>

            {items.length === 0 ? (
              <p className="mt-4 text-xs text-[#B9B3B0]/70">{group.emptyText}</p>
            ) : (
              <ul className="mt-2 divide-y divide-white/[0.08]">
                {items.map(({ finding, index }) => {
                  const statusSelectId = `finding-status-${finding.parameter_id}-${index}`;
                  const reasonInputId = `finding-reason-${finding.parameter_id}-${index}`;
                  const isEditing = editingIndex === index && activeEdit !== null;
                  const title = getParameterTitle(finding.parameter_id, finding.label);
                  const guidance = PARAMETER_GUIDANCE[finding.parameter_id];
                  const importanceLabel =
                    PRIORITY_LABELS[finding.priority] ?? finding.priority;

                  return (
                    <li
                      key={finding.finding_id || `${finding.parameter_id}-${index}`}
                      className={`min-w-0 py-5 first:pt-4 last:pb-1 ${
                        group.status === "Conflict"
                          ? "border-l-2 border-rose-400/55 pl-4"
                          : ""
                      }`}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="flex min-w-0 flex-wrap items-center gap-2">
                          <span className="text-[15px] font-medium text-[#FFFFFF] wrap-anywhere">
                            {title}
                          </span>
                          <span
                            className={`rounded border px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-[0.06em] ${PRIORITY_STYLES[finding.priority] ?? PRIORITY_STYLES.Optional}`}
                          >
                            {importanceLabel}
                          </span>
                        </div>

                        <div className="flex items-center gap-4">
                          <button
                            type="button"
                            onClick={() => startEdit(index, finding)}
                            aria-label={`Edit ${title}`}
                            className="text-xs font-medium text-[#B9B3B0] transition-colors hover:text-[#FF6A1A] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDismiss(index)}
                            aria-label={`Remove ${title}`}
                            className="text-xs font-medium text-[#B9B3B0]/80 transition-colors hover:text-rose-300 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
                          >
                            Remove
                          </button>
                        </div>
                      </div>

                      {isEditing ? (
                        <div
                          onKeyDown={(e) => {
                            if (e.key === "Escape") {
                              setEditState(null);
                            }
                          }}
                          className="mt-3 space-y-3 rounded-r-md border-l-2 border-[#E5531B]/65 bg-white/[0.025] py-3 pl-4 pr-3"
                        >
                          <div className="flex flex-wrap items-center gap-2.5">
                            <label
                              htmlFor={statusSelectId}
                              className="font-mono text-[11px] uppercase tracking-[0.12em] text-[#B9B3B0]"
                            >
                              Status:
                            </label>
                            <select
                              id={statusSelectId}
                              value={activeEdit.status}
                              onChange={(e) =>
                                setEditState((prev) =>
                                  prev
                                    ? {
                                        ...prev,
                                        status: e.target.value as FindingStatus,
                                      }
                                    : null
                                )
                              }
                              style={{ colorScheme: "dark" }}
                              className="rounded-md border border-white/15 bg-[#141318] px-2.5 py-1 text-xs text-white outline-none focus:border-[#E5531B] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
                            >
                              <option value="Confirmed" className="bg-[#141318] text-white">
                                {STATUS_LABELS.Confirmed}
                              </option>
                              <option value="Unclear" className="bg-[#141318] text-white">
                                {STATUS_LABELS.Unclear}
                              </option>
                              <option value="Missing" className="bg-[#141318] text-white">
                                {STATUS_LABELS.Missing}
                              </option>
                              <option value="Conflict" className="bg-[#141318] text-white">
                                {STATUS_LABELS.Conflict}
                              </option>
                            </select>
                          </div>

                          <div>
                            <label htmlFor={reasonInputId} className="sr-only">
                              Explanation for {title}
                            </label>
                            <textarea
                              id={reasonInputId}
                              value={activeEdit.reason}
                              onChange={(e) =>
                                setEditState((prev) =>
                                  prev
                                    ? { ...prev, reason: e.target.value }
                                    : null
                                )
                              }
                              rows={2}
                              className="w-full resize-y rounded-xs border-0 border-b border-white/[0.14] bg-transparent py-1.5 text-xs leading-relaxed text-[#FFFFFF] placeholder:text-[#78726E] outline-none focus:border-[#E5531B]"
                            />
                          </div>

                          {activeEdit.status === "Confirmed" &&
                            (!finding.evidence || finding.evidence.length === 0) &&
                            !finding.quote?.trim() &&
                            !finding.quote_2?.trim() && (
                              <div>
                                <label
                                  htmlFor={`finding-manual-brief-${finding.parameter_id}-${index}`}
                                  className="block font-mono text-[10px] uppercase tracking-[0.12em] text-[#B9B3B0]"
                                >
                                  Confirmed detail for the brief
                                </label>
                                <input
                                  id={`finding-manual-brief-${finding.parameter_id}-${index}`}
                                  type="text"
                                  value={activeEdit.manualBriefValue}
                                  onChange={(e) =>
                                    setEditState((prev) =>
                                      prev
                                        ? {
                                            ...prev,
                                            manualBriefValue: e.target.value,
                                          }
                                        : null
                                    )
                                  }
                                  placeholder="Enter confirmed detail to include in your brief..."
                                  className="mt-1 w-full rounded-xs border-0 border-b border-white/[0.14] bg-transparent py-1.5 text-xs text-[#FFFFFF] placeholder:text-[#78726E] outline-none focus:border-[#E5531B]"
                                />
                              </div>
                            )}

                          <div className="flex items-center gap-4 pt-1">
                            <button
                              type="button"
                              onClick={() => saveEdit(index, finding)}
                              className="rounded-full bg-[#E5531B] px-4 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[#FF6A1A] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
                            >
                              Save
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditState(null)}
                              className="rounded-sm text-xs font-medium text-[#B9B3B0] transition-colors hover:text-[#FFFFFF] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      ) : (
                        <div className="mt-2 space-y-1.5">
                          <p className="text-sm leading-relaxed text-[#B9B3B0] wrap-anywhere">
                            {finding.reason}
                          </p>
                          {finding.status === "Unclear" && finding.vague_term && (
                            <p className="text-xs text-amber-200/90 wrap-anywhere">
                              Unclear phrase:{" "}
                              <span className="rounded bg-amber-500/15 px-1.5 py-0.5 font-medium text-amber-200">
                                &ldquo;{finding.vague_term}&rdquo;
                              </span>
                            </p>
                          )}
                          {finding.status === "Missing" && guidance?.whyItMatters && (
                            <p className="text-xs leading-relaxed text-[#B9B3B0]/80">
                              <span className="font-medium text-[#D8D3D0]">
                                Why it matters:{" "}
                              </span>
                              {guidance.whyItMatters}
                            </p>
                          )}
                        </div>
                      )}

                      <EvidenceSnippet
                        originalText={originalText}
                        answersById={answersById}
                        finding={finding}
                      />
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        );
      })}
    </section>
  );
}
