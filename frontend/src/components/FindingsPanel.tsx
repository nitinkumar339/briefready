"use client";

import { useState } from "react";
import type { Finding, FindingStatus } from "@/types/analysis";
import { EvidenceSnippet } from "@/components/EvidenceSnippet";

interface FindingsPanelProps {
  findings: Finding[];
  originalText: string;
  onUpdateFinding: (index: number, updated: Finding) => void;
  onDismissFinding: (index: number) => void;
}

const GROUPS: { status: FindingStatus; title: string; badge: string }[] = [
  { status: "Conflict", title: "Conflicts", badge: "bg-red-100 text-red-800 border-red-200" },
  { status: "Confirmed", title: "Confirmed", badge: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  { status: "Unclear", title: "Unclear", badge: "bg-amber-100 text-amber-900 border-amber-200" },
  { status: "Missing", title: "Missing", badge: "bg-slate-100 text-slate-700 border-slate-200" },
];

const PRIORITY_STYLES: Record<string, string> = {
  Blocker: "bg-rose-100 text-rose-800",
  Important: "bg-blue-100 text-blue-800",
  Optional: "bg-slate-100 text-slate-600",
};

export function FindingsPanel({
  findings,
  originalText,
  onUpdateFinding,
  onDismissFinding,
}: FindingsPanelProps) {
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [draftReason, setDraftReason] = useState("");
  const [draftStatus, setDraftStatus] = useState<FindingStatus>("Unclear");

  const startEdit = (idx: number, f: Finding) => {
    setEditingIndex(idx);
    setDraftReason(f.reason);
    setDraftStatus(f.status);
  };

  const saveEdit = (idx: number, f: Finding) => {
    onUpdateFinding(idx, { ...f, reason: draftReason, status: draftStatus });
    setEditingIndex(null);
  };

  return (
    <section className="space-y-6">
      {GROUPS.map((group) => {
        const items = findings
          .map((finding, index) => ({ finding, index }))
          .filter(({ finding }) => finding.status === group.status);

        return (
          <div key={group.status} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <h3 className="text-sm font-semibold text-slate-900">{group.title}</h3>
              <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${group.badge}`}>
                {items.length}
              </span>
            </div>

            {items.length === 0 ? (
              <p className="mt-3 text-xs text-slate-500">No {group.title.toLowerCase()} findings.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {items.map(({ finding, index }) => (
                  <li key={`${finding.parameter_id}-${index}`} className="rounded-md border border-slate-200 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900">{finding.label}</span>
                        <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${PRIORITY_STYLES[finding.priority]}`}>
                          {finding.priority}
                        </span>
                        <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">
                          {finding.applicability}
                        </span>
                        {finding.vague_term && (
                          <span className="rounded bg-purple-100 px-2 py-0.5 text-[11px] font-medium text-purple-800">
                            Vague: &ldquo;{finding.vague_term}&rdquo;
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => startEdit(index, finding)}
                          className="text-xs font-medium text-blue-700 hover:underline"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => onDismissFinding(index)}
                          className="text-xs font-medium text-rose-700 hover:underline"
                        >
                          Dismiss
                        </button>
                      </div>
                    </div>

                    {editingIndex === index ? (
                      <div className="mt-2 space-y-2 rounded bg-slate-50 p-2">
                        <div className="flex items-center gap-2">
                          <label className="text-xs font-medium text-slate-700">Status:</label>
                          <select
                            value={draftStatus}
                            onChange={(e) => setDraftStatus(e.target.value as FindingStatus)}
                            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                          >
                            <option value="Confirmed">Confirmed</option>
                            <option value="Unclear">Unclear</option>
                            <option value="Missing">Missing</option>
                            <option value="Conflict">Conflict</option>
                          </select>
                        </div>
                        <textarea
                          value={draftReason}
                          onChange={(e) => setDraftReason(e.target.value)}
                          rows={2}
                          className="w-full rounded border border-slate-300 bg-white p-2 text-xs"
                        />
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => saveEdit(index, finding)}
                            className="rounded bg-slate-900 px-2.5 py-1 text-xs font-medium text-white"
                          >
                            Save
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingIndex(null)}
                            className="rounded border border-slate-300 px-2.5 py-1 text-xs text-slate-700"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    ) : (
                      <p className="mt-1.5 text-xs text-slate-700">{finding.reason}</p>
                    )}

                    <EvidenceSnippet originalText={originalText} finding={finding} />
                  </li>
                ))}
              </ul>
            )}
          </div>
        );
      })}
    </section>
  );
}
