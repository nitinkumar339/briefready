"use client";

import { useState } from "react";
import { exportBrief } from "@/lib/api";
import { TO_BE_CONFIRMED, type ProjectBrief, type Question } from "@/types/analysis";

interface DraftBriefEditorProps {
  brief: ProjectBrief;
  questions: Question[];
  onChange: (updated: ProjectBrief) => void;
}

const STRING_FIELDS: { key: keyof ProjectBrief; label: string }[] = [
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

const LIST_FIELDS: { key: "pages_and_scope" | "features" | "integrations"; label: string }[] = [
  { key: "pages_and_scope", label: "Pages and Scope (comma-separated)" },
  { key: "features", label: "Features (comma-separated)" },
  { key: "integrations", label: "Integrations (comma-separated)" },
];

export function DraftBriefEditor({
  brief,
  questions,
  onChange,
}: DraftBriefEditorProps) {
  const [copied, setCopied] = useState(false);

  const handleCopyBrief = async () => {
    try {
      const exported = await exportBrief({
        brief,
        questions,
        format: "markdown",
      });
      await navigator.clipboard.writeText(exported.formatted_text);
    } catch {
      const fallback = JSON.stringify(brief, null, 2);
      await navigator.clipboard.writeText(fallback);
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2.5">
          <h2 className="text-base font-semibold text-slate-900">
            Editable Draft Project Brief
          </h2>
          <span className="rounded-full border border-amber-300 bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900">
            {brief.draft_notice || "Draft, not agreed"}
          </span>
        </div>
        <button
          type="button"
          onClick={handleCopyBrief}
          className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
        >
          {copied ? "Copied Brief!" : "Copy Brief"}
        </button>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
        {STRING_FIELDS.map(({ key, label }) => {
          const val = String(brief[key] ?? TO_BE_CONFIRMED);
          const isUnresolved = val === TO_BE_CONFIRMED;
          return (
            <div key={key}>
              <label className="block text-xs font-medium text-slate-700">
                {label}
              </label>
              <input
                type="text"
                value={val}
                onChange={(e) =>
                  onChange({
                    ...brief,
                    [key]: e.target.value || TO_BE_CONFIRMED,
                  })
                }
                className={`mt-1 w-full rounded border px-2.5 py-1.5 text-xs focus:border-slate-900 focus:outline-none ${
                  isUnresolved
                    ? "border-amber-300 bg-amber-50/40 text-amber-900"
                    : "border-slate-300 bg-white text-slate-900"
                }`}
              />
            </div>
          );
        })}

        {LIST_FIELDS.map(({ key, label }) => {
          const val = brief[key].join(", ");
          const isUnresolved =
            brief[key].length === 1 && brief[key][0] === TO_BE_CONFIRMED;
          return (
            <div key={key} className="md:col-span-2">
              <label className="block text-xs font-medium text-slate-700">
                {label}
              </label>
              <input
                type="text"
                value={val}
                onChange={(e) => {
                  const items = e.target.value
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean);
                  onChange({
                    ...brief,
                    [key]: items.length > 0 ? items : [TO_BE_CONFIRMED],
                  });
                }}
                className={`mt-1 w-full rounded border px-2.5 py-1.5 text-xs focus:border-slate-900 focus:outline-none ${
                  isUnresolved
                    ? "border-amber-300 bg-amber-50/40 text-amber-900"
                    : "border-slate-300 bg-white text-slate-900"
                }`}
              />
            </div>
          );
        })}
      </div>
    </section>
  );
}
