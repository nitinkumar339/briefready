"use client";

import type { Finding } from "@/types/analysis";

interface EvidenceSnippetProps {
  originalText: string;
  finding: Finding;
}

export function EvidenceSnippet({ originalText, finding }: EvidenceSnippetProps) {
  if (!finding.quote) {
    return (
      <p className="mt-2 text-xs italic text-slate-500">
        No quote in original request (Missing requirement — no evidence fabricated).
      </p>
    );
  }

  const renderContext = (
    quote: string,
    start?: number | null,
    end?: number | null,
    label?: string
  ) => {
    const hasOffsets =
      typeof start === "number" &&
      typeof end === "number" &&
      start >= 0 &&
      end <= originalText.length &&
      end > start;

    const before = hasOffsets
      ? originalText.slice(Math.max(0, start - 30), start)
      : "";
    const after = hasOffsets
      ? originalText.slice(end, Math.min(originalText.length, end + 30))
      : "";

    return (
      <div className="mt-2 rounded border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-slate-800">
        <div className="flex items-center justify-between gap-2 text-[11px] font-medium text-amber-900">
          <span>{label ?? "Verified Evidence Quote"}</span>
          {hasOffsets && (
            <span className="font-mono text-[10px] text-amber-700">
              chars {start}–{end}
            </span>
          )}
        </div>
        <p className="mt-1 leading-relaxed">
          {before && <span className="text-slate-500">…{before}</span>}
          <mark className="rounded bg-amber-200 px-1 py-0.5 font-medium text-slate-950">
            {quote}
          </mark>
          {after && <span className="text-slate-500">{after}…</span>}
        </p>
      </div>
    );
  };

  return (
    <div>
      {renderContext(
        finding.quote,
        finding.quote_start,
        finding.quote_end,
        finding.status === "Conflict" ? "Quote 1" : "Verified Evidence Quote"
      )}
      {finding.quote_2 &&
        renderContext(
          finding.quote_2,
          finding.quote_2_start,
          finding.quote_2_end,
          finding.status === "Conflict" ? "Conflicting Quote 2" : "Additional Evidence"
        )}
    </div>
  );
}
