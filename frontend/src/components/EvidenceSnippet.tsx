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
    return null;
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
      ? sourceText.slice(Math.max(0, start - 32), start)
      : "";
    const after = hasOffsets
      ? sourceText.slice(end, Math.min(sourceText.length, end + 32))
      : "";

    return (
      <div className="mt-2.5 min-w-0 rounded-lg border border-white/[0.08] bg-white/[0.02] px-3.5 py-2.5 text-xs text-[#B9B3B0]">
        <div className="text-[11px] font-medium text-[#D8D3D0]">
          {label ?? "Supporting quote"}
        </div>
        <p className="mt-1 leading-relaxed wrap-anywhere">
          {before && <span className="text-[#B9B3B0]/70">…{before}</span>}
          <mark className="wrap-anywhere rounded bg-[#FF6A1A]/18 px-1.5 py-0.5 font-medium text-white">
            &ldquo;{quote}&rdquo;
          </mark>
          {after && <span className="text-[#B9B3B0]/70">{after}…</span>}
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
            ? "From your follow-up answer"
            : finding.status === "Conflict"
              ? `Statement ${idx + 1} from your description`
              : "From your project description";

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
          finding.status === "Conflict"
            ? "Statement 1 from your description"
            : "From your project description"
        )}
      {finding.quote_2 &&
        renderContext(
          finding.quote_2,
          originalText,
          finding.quote_2_start,
          finding.quote_2_end,
          finding.status === "Conflict"
            ? "Conflicting statement 2"
            : "Additional supporting quote"
        )}
    </div>
  );
}
