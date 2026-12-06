"use client";

import { ClarityCanvas } from "@/components/intro/ClarityCanvas";
import { TransitionLink } from "@/components/providers/TransitionShell";

export function HeroSection() {
  return (
    <section
      id="top"
      className="relative flex min-h-[700px] items-center overflow-hidden bg-[#0b0a0d] pt-[76px] lg:min-h-[100svh]"
    >
      {/* Ambient radial depth */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "radial-gradient(circle at 74% 46%, rgba(255, 106, 26, 0.11), transparent 46%), radial-gradient(circle at 86% 68%, rgba(255, 46, 126, 0.08), transparent 44%)",
        }}
      />

      <ClarityCanvas />

      {/* Readability gradient over canvas on small screens */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-gradient-to-r from-[#0b0a0d]/90 via-[#0b0a0d]/60 to-transparent lg:via-[#0b0a0d]/35"
      />

      <div className="relative z-10 mx-auto w-full max-w-7xl px-6 py-20 sm:px-10 lg:px-14 lg:py-24">
        <div className="max-w-3xl">
          <p className="hero-reveal hero-delay-1 inline-flex items-center gap-2.5 font-mono text-[11px] uppercase tracking-[0.22em] text-[#ffb27a] sm:text-xs">
            <span className="h-1.5 w-1.5 rounded-full bg-[#ff6a1a]" />
            Evidence-First Project Scoping
          </p>

          <h1 className="hero-reveal hero-delay-2 mt-5 text-[clamp(2.85rem,6.6vw,6.15rem)] font-medium leading-[0.96] tracking-[-0.03em] text-[#f3f1ee]">
            Great projects
            <br />
            begin with{" "}
            <span className="font-serif italic font-normal text-ember-gradient pr-[0.06em]">
              clarity.
            </span>
          </h1>

          <p className="hero-reveal hero-delay-3 mt-7 max-w-xl text-base leading-[1.62] text-[#a7a4a0] sm:text-lg">
            Turn scattered ideas and unclear client requirements into structured,
            evidence-backed project briefs.
          </p>

          <div className="hero-reveal hero-delay-4 mt-10 flex flex-wrap items-center gap-3.5">
            <TransitionLink
              href="/workspace"
              className="btn-ember-gradient inline-flex items-center gap-3.5 rounded-lg px-6 py-3.5 text-sm font-semibold text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] sm:text-[15px]"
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

            <a
              href="#story"
              className="inline-flex items-center gap-2.5 rounded-lg border border-white/15 bg-white/[0.04] px-5 py-3.5 text-sm font-medium text-[#f3f1ee] transition-colors duration-200 hover:border-white/30 hover:bg-white/[0.08] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
            >
              <span>See the transformation</span>
            </a>
          </div>
        </div>
      </div>

      {/* Subtle scroll cue */}
      <a
        href="#story"
        aria-label="Scroll to product story"
        className="absolute bottom-7 left-6 z-10 inline-flex items-center gap-3 rounded-sm text-xs font-mono uppercase tracking-[0.18em] text-[#9a9896] transition-colors hover:text-[#f3f1ee] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A] sm:left-10 lg:left-14"
      >
        <span
          aria-hidden="true"
          className="relative h-8 w-px overflow-hidden bg-white/15"
        >
          <span className="scroll-cue-bar absolute inset-0 bg-gradient-to-b from-[#ffb27a] to-[#ff2e7e]" />
        </span>
        <span>Scroll to explore</span>
      </a>
    </section>
  );
}
