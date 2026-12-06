"use client";

import { TransitionLink } from "@/components/providers/TransitionShell";
import { useWorkspaceSession } from "@/context/WorkspaceSessionContext";
import { useInView } from "@/hooks/useInView";

export function ClosingCtaSection() {
  const { loadSampleRequest } = useWorkspaceSession();
  const { ref, inView } = useInView<HTMLDivElement>({ threshold: 0.2 });

  return (
    <section className="relative overflow-hidden border-t border-white/[0.08] bg-[#0b0a0d] pt-24 pb-16 sm:pt-32 sm:pb-20">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-80"
        style={{
          background:
            "radial-gradient(ellipse 65% 70% at 50% 0%, rgba(255, 106, 26, 0.14), transparent 72%)",
        }}
      />

      <div
        ref={ref}
        data-in={inView ? "true" : "false"}
        className="reveal-up relative z-10 mx-auto max-w-4xl px-6 text-center sm:px-10"
      >
        <p className="font-mono text-xs uppercase tracking-[0.24em] text-[#ffb27a]">
          Start Analyzing
        </p>

        <h2 className="mt-5 text-[clamp(2.25rem,5vw,4.35rem)] font-medium leading-[1.04] tracking-[-0.03em] text-[#f3f1ee]">
          Enter the workspace and{" "}
          <span className="font-serif italic font-normal text-ember-gradient pr-[0.06em]">
            audit your next brief.
          </span>
        </h2>

        <p className="mx-auto mt-6 max-w-xl text-base leading-relaxed text-[#9a9896]">
          Paste a client email or launch immediately with our sample bakery
          request — processed strictly in memory with zero database persistence.
        </p>

        <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
          <TransitionLink
            href="/workspace"
            className="btn-ember-gradient inline-flex items-center gap-3.5 rounded-lg px-7 py-4 text-sm font-semibold text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] sm:text-base"
          >
            <span>Start Your Brief</span>
            <span aria-hidden="true" className="h-4 w-px bg-white/35" />
            <svg
              aria-hidden="true"
              viewBox="0 0 14 14"
              fill="none"
              className="cta-arrow h-4 w-4"
            >
              <path
                d="M2.5 11.5L11.5 2.5M11.5 2.5H4.5M11.5 2.5V9.5"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </TransitionLink>

          <TransitionLink
            href="/workspace"
            onBeforeNavigate={loadSampleRequest}
            className="inline-flex items-center gap-2 rounded-lg border border-white/15 bg-white/[0.04] px-6 py-4 text-sm font-medium text-[#f3f1ee] transition-colors hover:border-white/30 hover:bg-white/[0.08] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
          >
            <span>Try with Sample Request</span>
          </TransitionLink>
        </div>
      </div>

      <footer className="relative z-10 mx-auto mt-24 flex max-w-7xl flex-wrap items-center justify-between gap-4 border-t border-white/[0.08] px-6 pt-8 text-xs text-[#8d8a8f] sm:px-10 lg:px-14">
        <p>
          <span className="font-medium text-[#f3f1ee]">BriefReady</span> —
          Evidence-first project brief generator · Team ChakraView
        </p>
        <div className="flex items-center gap-6">
          <a
            href="#story"
            className="rounded-sm transition-colors hover:text-[#f3f1ee] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
          >
            Transformation
          </a>
          <a
            href="#how-it-works"
            className="rounded-sm transition-colors hover:text-[#f3f1ee] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
          >
            How It Works
          </a>
          <TransitionLink
            href="/workspace"
            className="rounded-sm transition-colors hover:text-[#ffb27a] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
          >
            Workspace
          </TransitionLink>
        </div>
      </footer>
    </section>
  );
}
