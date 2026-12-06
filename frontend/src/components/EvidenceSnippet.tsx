"use client";

import type { Evidence, Finding } from "@/types/analysis";

interface EvidenceSnippetProps {
  originalText: string;
  answersById?: Record<string, string>;
  finding: Finding;
}

export function EvidenceSnippet({
  originalText,
  answersById,
  finding,
}: EvidenceSnippetProps) {
  const evidenceItems = finding.evidence ?? [];

  if (evidenceItems.length === 0 && !finding.quote) {
    return (
      <p className="mt-2.5 text-xs italic text-[#B9B3B0]/80">
        No quote in original request (Missing requirement — no evidence fabricated).
      </p>
    );
  }

  const renderContext = (
    quote: string,
    sourceText: string,
    start?: number | null,
    end?: number | null,
    label?: string
  ) => {
    const hasOffsets =
      typeof start === "number" &&
      typeof end === "number" &&
      start >= 0 &&
      end <= sourceText.length &&
      end > start;

    const before = hasOffsets
      ? sourceText.slice(Math.max(0, start - 30), start)
      : "";
    const after = hasOffsets
      ? sourceText.slice(end, Math.min(sourceText.length, end + 30))
      : "";

    return (
      <div className="mt-2.5 min-w-0 rounded-r-md border-l-2 border-[#E5531B]/65 bg-white/[0.025] py-2.5 pl-3.5 pr-3 text-xs text-[#B9B3B0]">
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-medium text-[#FFFFFF]">
          <span>{label ?? "Verified Evidence Quote"}</span>
          {hasOffsets && (
            <span className="font-mono text-[10px] tracking-[0.04em] text-[#B9B3B0]/85">
              chars {start}–{end}
            </span>
          )}
        </div>
        <p className="mt-1.5 leading-relaxed wrap-anywhere">
          {before && <span className="text-[#B9B3B0]/75">…{before}</span>}
          <mark className="wrap-anywhere rounded bg-[#FF6A1A]/22 px-1.5 py-0.5 font-medium text-white">
            {quote}
          </mark>
          {after && <span className="text-[#B9B3B0]/75">{after}…</span>}
        </p>
      </div>
    );
  };

  if (evidenceItems.length > 0) {
    return (
      <div className="min-w-0">
        {evidenceItems.map((ev: Evidence, idx: number) => {
          const isAnswer = ev.source === "client_answer";
          const sourceText = isAnswer
            ? (answersById?.[ev.source_id] ?? "")
            : originalText;
          const label = isAnswer
            ? `Client Answer (${ev.source_id})`
            : finding.status === "Conflict"
              ? `Original Request · Quote ${idx + 1}`
              : "Original Request";

          return (
            <div key={`${ev.source}-${ev.source_id}-${ev.quote_start}-${ev.quote_end}-${idx}`}>
              {renderContext(
                ev.quote,
                sourceText,
                ev.quote_start,
                ev.quote_end,
                label
              )}
            </div>
          );
        })}
      </div>
    );
  }

  return (
    <div className="min-w-0">
      {finding.quote &&
        renderContext(
          finding.quote,
          originalText,
          finding.quote_start,
          finding.quote_end,
          finding.status === "Conflict" ? "Quote 1" : "Verified Evidence Quote"
        )}
      {finding.quote_2 &&
        renderContext(
          finding.quote_2,
          originalText,
          finding.quote_2_start,
          finding.quote_2_end,
          finding.status === "Conflict" ? "Conflicting Quote 2" : "Additional Evidence"
        )}
    </div>
  );
}
