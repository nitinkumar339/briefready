"use client";

import { useState } from "react";
import type { Finding, FindingStatus } from "@/types/analysis";
import { EvidenceSnippet } from "@/components/EvidenceSnippet";

interface FindingsPanelProps {
  findings: Finding[];
  originalText: string;
  answersById?: Record<string, string>;
  onUpdateFinding: (index: number, updated: Finding) => void;
  onDismissFinding: (index: number) => void;
}

interface EditDraftState {
  findingsRef: Finding[];
  index: number;
  reason: string;
  status: FindingStatus;
}

const GROUPS: { status: FindingStatus; title: string; badge: string }[] = [
  {
    status: "Conflict",
    title: "Conflicts",
    badge: "border-rose-400/30 bg-rose-500/12 text-rose-300",
  },
  {
    status: "Confirmed",
    title: "Confirmed",
    badge: "border-emerald-400/30 bg-emerald-500/12 text-emerald-300",
  },
  {
    status: "Unclear",
    title: "Unclear",
    badge: "border-amber-400/30 bg-amber-500/12 text-amber-300",
  },
  {
    status: "Missing",
    title: "Missing",
    badge: "border-white/15 bg-white/[0.05] text-[#B9B3B0]",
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
    });
  };

  const saveEdit = (idx: number, f: Finding) => {
    if (!activeEdit) return;
    onUpdateFinding(idx, {
      ...f,
      reason: activeEdit.reason,
      status: activeEdit.status,
    });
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
            <div className="flex items-center justify-between border-b border-white/[0.08] pb-3">
              <h3 className="font-serif text-2xl leading-tight tracking-[-0.01em] text-[#FFFFFF]">
                {group.title}
              </h3>
              <span
                className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium tabular-nums ${group.badge}`}
              >
                {items.length}
              </span>
            </div>

            {items.length === 0 ? (
              <p className="mt-4 text-xs text-[#B9B3B0]/70">
                No {group.status.toLowerCase()} findings.
              </p>
            ) : (
              <ul className="mt-2 divide-y divide-white/[0.08]">
                {items.map(({ finding, index }) => {
                  const statusSelectId = `finding-status-${finding.parameter_id}-${index}`;
                  const reasonInputId = `finding-reason-${finding.parameter_id}-${index}`;
                  const isEditing = editingIndex === index && activeEdit !== null;

                  return (
                    <li
                      key={finding.finding_id || `${finding.parameter_id}-${index}`}
                      className="min-w-0 py-5 first:pt-4 last:pb-1"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="flex min-w-0 flex-wrap items-center gap-2">
                          <span className="text-[15px] font-medium text-[#FFFFFF] wrap-anywhere">
                            {finding.label}
                          </span>
                          <span
                            className={`rounded border px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-[0.06em] ${PRIORITY_STYLES[finding.priority] ?? PRIORITY_STYLES.Optional}`}
                          >
                            {finding.priority}
                          </span>
                          <span className="rounded border border-white/10 bg-white/[0.04] px-2 py-0.5 font-mono text-[10px] text-[#B9B3B0]">
                            {finding.applicability}
                          </span>
                          {finding.resolution && finding.resolution.state !== "unresolved" && (
                            <span className="rounded border border-emerald-400/25 bg-emerald-500/10 px-2 py-0.5 font-mono text-[10px] uppercase text-emerald-300">
                              {finding.resolution.state}
                            </span>
                          )}
                          {finding.vague_term && (
                            <span className="wrap-anywhere rounded border border-purple-400/25 bg-purple-500/12 px-2 py-0.5 font-mono text-[10px] font-medium text-purple-200">
                              Vague: &ldquo;{finding.vague_term}&rdquo;
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-4">
                          <button
                            type="button"
                            onClick={() => startEdit(index, finding)}
                            aria-label={`Edit ${finding.label}`}
                            className="text-xs font-medium text-[#B9B3B0] transition-colors hover:text-[#FF6A1A] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDismiss(index)}
                            aria-label={`Dismiss ${finding.label}`}
                            className="text-xs font-medium text-[#B9B3B0]/80 transition-colors hover:text-rose-300 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
                          >
                            Dismiss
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
                              className="rounded-md border border-white/15 bg-[#141318] px-2.5 py-1 text-xs text-white outline-none focus:border-[#E5531B] focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
                            >
                              <option value="Confirmed" className="bg-[#141318] text-white">
                                Confirmed
                              </option>
                              <option value="Unclear" className="bg-[#141318] text-white">
                                Unclear
                              </option>
                              <option value="Missing" className="bg-[#141318] text-white">
                                Missing
                              </option>
                              <option value="Conflict" className="bg-[#141318] text-white">
                                Conflict
                              </option>
                            </select>
                          </div>

                          <div>
                            <label htmlFor={reasonInputId} className="sr-only">
                              Finding reason for {finding.label}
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
                              className="w-full resize-y rounded-xs border-0 border-b border-white/[0.14] bg-transparent py-1.5 text-xs leading-relaxed text-[#FFFFFF] placeholder:text-[#78726E] outline-none focus:border-[#E5531B] focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
                            />
                          </div>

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
                        <p className="mt-2 text-sm leading-relaxed text-[#B9B3B0] wrap-anywhere">
                          {finding.reason}
                        </p>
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
