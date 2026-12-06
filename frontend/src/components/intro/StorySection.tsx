"use client";

import { useEffect, useRef, useState } from "react";

interface StoryStage {
  id: string;
  step: string;
  label: string;
  headline: string;
  detail: string;
}

const STAGES: StoryStage[] = [
  {
    id: "scattered",
    step: "01",
    label: "Scattered Requirements",
    headline: "Raw client notes arrive fragmented and ambiguous.",
    detail:
      "Mixed messages across emails, chats, and meeting notes bury contradictory asks and subjective expectations inside casual prose.",
  },
  {
    id: "analysis",
    step: "02",
    label: "AI Analysis",
    headline: "Claims anchor to exact character offsets — never guesswork.",
    detail:
      "Parameters are extracted strictly against verbatim request substrings while rule checks surface vague descriptors and direct conflicts.",
  },
  {
    id: "clear",
    step: "03",
    label: "Clear Requirements",
    headline: "Ambiguity separates into confirmed facts and open questions.",
    detail:
      "Confirmed items cite verified quotes, conflicts highlight the exact clashing statements, and missing gaps become prioritized client prompts.",
  },
  {
    id: "brief",
    step: "04",
    label: "Structured Brief",
    headline: "An honest draft brief replaces fragile assumptions.",
    detail:
      "Confirmed evidence populates the editable draft while unresolved parameters remain clearly flagged as To be confirmed.",
  },
];

const MANIFESTO_WORDS: { text: string; emphasize?: boolean; threshold: number }[] = [
  { text: "Unclear", threshold: 0 },
  { text: "client", threshold: 0 },
  { text: "requests", threshold: 0 },
  { text: "blur", threshold: 0.08 },
  { text: "scope", threshold: 0.14 },
  { text: "before", threshold: 0.2 },
  { text: "work", threshold: 0.26 },
  { text: "begins", threshold: 0.32 },
  { text: "—", threshold: 0.38 },
  { text: "until", threshold: 0.44 },
  { text: "every", threshold: 0.5 },
  { text: "claim", threshold: 0.56 },
  { text: "anchors", emphasize: true, threshold: 0.62 },
  { text: "to", emphasize: true, threshold: 0.68 },
  { text: "evidence.", emphasize: true, threshold: 0.74 },
];

export function StorySection() {
  const trackRef = useRef<HTMLDivElement | null>(null);
  const [activeStage, setActiveStage] = useState(0);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    const track = trackRef.current;
    if (!track) return;

    const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let rafId = 0;

    const updateFromScroll = () => {
      rafId = 0;
      if (motionQuery.matches || window.innerWidth < 1024) {
        return;
      }

      const rect = track.getBoundingClientRect();
      const scrollable = Math.max(1, rect.height - window.innerHeight);
      const raw = Math.min(1, Math.max(0, -rect.top / scrollable));

      setProgress(raw);
      const nextStage = Math.min(3, Math.floor(raw * 4));
      setActiveStage((prev) => (prev === nextStage ? prev : nextStage));
    };

    const onScroll = () => {
      if (!rafId) {
        rafId = window.requestAnimationFrame(updateFromScroll);
      }
    };

    const initFrame = window.requestAnimationFrame(updateFromScroll);
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });

    return () => {
      window.cancelAnimationFrame(initFrame);
      if (rafId) window.cancelAnimationFrame(rafId);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, []);

  const current = STAGES[activeStage];

  return (
    <section
      id="story"
      aria-labelledby="story-heading"
      className="relative border-t border-white/[0.08] bg-[#0b0a0d]"
    >
      {/* Mobile & Tablet stacked progression (< lg) */}
      <div className="mx-auto max-w-7xl px-6 py-20 sm:px-10 lg:hidden">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="font-mono text-[11px] uppercase tracking-[0.22em] text-[#ff6a1a]">
            Product Story
          </span>
          <span className="rounded-full border border-white/15 bg-white/[0.04] px-3 py-1 font-mono text-[10px] uppercase tracking-[0.14em] text-[#9a9896]">
            Illustrative Example — Not Live AI Output
          </span>
        </div>

        <h2
          id="story-heading-mobile"
          className="mt-5 text-3xl font-medium leading-[1.08] tracking-[-0.02em] text-[#f3f1ee] sm:text-4xl"
        >
          Unclear client requests blur scope — until every claim{" "}
          <span className="font-serif italic font-normal text-ember-gradient">
            anchors to evidence.
          </span>
        </h2>

        <div className="mt-10 space-y-5">
          {STAGES.map((stage, idx) => (
            <div
              key={stage.id}
              className="card-frame rounded-2xl"
            >
              <div className="card-frame-inner rounded-[15px] p-5">
                <div className="flex items-center justify-between">
                  <span className="font-serif text-2xl italic text-[#f3f1ee]/35">
                    {stage.step}
                  </span>
                  <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-[#ffb27a]">
                    {stage.label}
                  </span>
                </div>
                <h3 className="mt-3 text-lg font-medium text-[#f3f1ee]">
                  {stage.headline}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-[#9a9896]">
                  {stage.detail}
                </p>
                <div className="mt-4 border-t border-white/10 pt-4">
                  <StageVisual stageIndex={idx} />
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Desktop sticky narrative track (lg+) */}
      <div ref={trackRef} className="hidden lg:block lg:min-h-[280vh]">
        <div className="sticky top-0 flex min-h-screen items-center py-20">
          <div className="mx-auto w-full max-w-7xl px-14">
            <div className="mb-8 flex items-center justify-between gap-4">
              <span className="font-mono text-xs uppercase tracking-[0.22em] text-[#ff6a1a]">
                Product Transformation
              </span>
              <span className="rounded-full border border-white/15 bg-white/[0.04] px-3.5 py-1 font-mono text-[11px] uppercase tracking-[0.14em] text-[#9a9896]">
                Illustrative Walkthrough · Live Analysis Runs Inside Workspace
              </span>
            </div>

            <div className="grid grid-cols-12 items-center gap-12">
              {/* Left Narrative & Blur-to-Sharp Headline */}
              <div className="col-span-5 flex flex-col">
                <h2
                  id="story-heading"
                  className="text-[clamp(2rem,3.35vw,3.15rem)] font-medium leading-[1.1] tracking-[-0.025em] text-[#f3f1ee]"
                >
                  {MANIFESTO_WORDS.map((word, idx) => {
                    const isOn =
                      progress >= word.threshold || activeStage >= 3;
                    return (
                      <span key={`${word.text}-${idx}`}>
                        <span
                          data-on={isOn ? "true" : "false"}
                          className={`clarity-word ${
                            word.emphasize
                              ? "font-serif italic font-normal text-ember-gradient pr-[0.06em]"
                              : ""
                          }`}
                        >
                          {word.text}
                        </span>{" "}
                      </span>
                    );
                  })}
                </h2>

                <div className="mt-10 space-y-2 border-t border-white/10 pt-6">
                  {STAGES.map((stage, idx) => {
                    const isActive = activeStage === idx;
                    return (
                      <button
                        key={stage.id}
                        type="button"
                        onClick={() => {
                          setActiveStage(idx);
                          setProgress(Math.max(progress, idx / 3));
                        }}
                        className={`flex w-full items-center justify-between rounded-lg px-3.5 py-2.5 text-left transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] ${
                          isActive
                            ? "bg-white/[0.07] text-[#f3f1ee]"
                            : "text-[#8d8a8f] hover:bg-white/[0.03] hover:text-[#f3f1ee]/85"
                        }`}
                      >
                        <span className="flex items-center gap-3">
                          <span className="font-serif text-lg italic text-[#ffb27a]/80">
                            {stage.step}
                          </span>
                          <span className="text-sm font-medium tracking-[-0.01em]">
                            {stage.label}
                          </span>
                        </span>
                        <span
                          aria-hidden="true"
                          className={`h-1.5 w-1.5 rounded-full transition-opacity ${
                            isActive
                              ? "bg-[#ff6a1a] opacity-100"
                              : "bg-white/25 opacity-40"
                          }`}
                        />
                      </button>
                    );
                  })}
                </div>

                <div className="mt-6 min-h-[84px]">
                  <p className="text-sm font-medium text-[#f3f1ee]">
                    {current.headline}
                  </p>
                  <p className="mt-1.5 text-sm leading-relaxed text-[#9a9896]">
                    {current.detail}
                  </p>
                </div>
              </div>

              {/* Right Interactive Visual Composition */}
              <div className="col-span-7">
                <div className="card-frame rounded-[26px]">
                  <div className="card-frame-inner bg-dot-matrix relative overflow-hidden rounded-[25px] p-8">
                    <div className="flex items-center justify-between border-b border-white/10 pb-4">
                      <div className="flex items-center gap-2.5">
                        <span className="font-serif text-xl italic text-[#f3f1ee]/40">
                          {current.step}
                        </span>
                        <span className="font-mono text-xs uppercase tracking-[0.18em] text-[#ffb27a]">
                          {current.label}
                        </span>
                      </div>
                      <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#8d8a8f]">
                        Sample Illustration
                      </span>
                    </div>

                    <div className="mt-6 min-h-[340px]">
                      <StageVisual stageIndex={activeStage} />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function StageVisual({ stageIndex }: { stageIndex: number }) {
  if (stageIndex === 0) {
    return (
      <div className="space-y-3">
        <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-[#8d8a8f]">
          Incoming unstructured snippet
        </p>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-xl border border-white/10 bg-[#141318] p-3.5 text-xs leading-relaxed text-[#d7d4d0] sm:-rotate-1">
            &ldquo;We need a{" "}
            <span className="text-[#ffb27a]">modern e-commerce website</span>{" "}
            for our bakery...&rdquo;
          </div>
          <div className="rounded-xl border border-white/10 bg-[#141318] p-3.5 text-xs leading-relaxed text-[#d7d4d0] sm:rotate-1">
            &ldquo;...with{" "}
            <span className="text-[#f3f1ee]">online payments</span> and a daily
            pastry menu.&rdquo;
          </div>
          <div className="rounded-xl border border-white/10 bg-[#141318] p-3.5 text-xs leading-relaxed text-[#d7d4d0] sm:rotate-1">
            &ldquo;Maybe let customers{" "}
            <span className="text-[#ffb27a]">log in for loyalty points</span>
            ...&rdquo;
          </div>
          <div className="rounded-xl border border-white/10 bg-[#141318] p-3.5 text-xs leading-relaxed text-[#d7d4d0] sm:-rotate-1">
            &ldquo;...but keep it a{" "}
            <span className="text-[#ff2e7e]">simple static site</span>. Launch
            next month.&rdquo;
          </div>
        </div>
      </div>
    );
  }

  if (stageIndex === 1) {
    return (
      <div className="space-y-4">
        <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-[#8d8a8f]">
          Illustrative quote anchoring &amp; rule validation
        </p>
        <div className="rounded-xl border border-white/10 bg-[#100f13] p-4 text-xs leading-7 text-[#9a9896]">
          &ldquo;We need a{" "}
          <mark className="rounded bg-[#ffb27a]/20 px-1.5 py-0.5 text-[#ffb27a]">
            modern
          </mark>{" "}
          e-commerce website with{" "}
          <mark className="rounded bg-emerald-400/15 px-1.5 py-0.5 text-emerald-300">
            online payments
          </mark>{" "}
          and a daily pastry menu. Maybe let customers{" "}
          <mark className="rounded bg-rose-400/20 px-1.5 py-0.5 text-rose-200">
            log in for loyalty points
          </mark>
          , but keep it a{" "}
          <mark className="rounded bg-rose-400/20 px-1.5 py-0.5 text-rose-200">
            simple static site
          </mark>{" "}
          if possible.&rdquo;
        </div>
        <div className="flex flex-wrap gap-2">
          <span className="rounded-md border border-purple-400/30 bg-purple-400/10 px-2.5 py-1 font-mono text-[11px] text-purple-200">
            Vague term: &ldquo;modern&rdquo;
          </span>
          <span className="rounded-md border border-rose-400/30 bg-rose-400/10 px-2.5 py-1 font-mono text-[11px] text-rose-200">
            Conflict rule: Auth vs Static Site
          </span>
          <span className="rounded-md border border-emerald-400/30 bg-emerald-400/10 px-2.5 py-1 font-mono text-[11px] text-emerald-200">
            Verified quote offsets anchored
          </span>
        </div>
      </div>
    );
  }

  if (stageIndex === 2) {
    return (
      <div className="space-y-3">
        <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-[#8d8a8f]">
          Illustrative categorized findings &amp; blocker prompt
        </p>
        <div className="space-y-2.5">
          <div className="flex items-center justify-between rounded-xl border border-rose-400/25 bg-rose-950/25 px-3.5 py-2.5 text-xs">
            <span className="font-medium text-[#f3f1ee]">
              User Authentication vs Hosting
            </span>
            <span className="rounded bg-rose-500/20 px-2 py-0.5 font-mono text-[10px] text-rose-200">
              Conflict · Blocker
            </span>
          </div>
          <div className="flex items-center justify-between rounded-xl border border-emerald-400/25 bg-emerald-950/20 px-3.5 py-2.5 text-xs">
            <span className="font-medium text-[#f3f1ee]">
              Payment Gateway (&ldquo;online payments&rdquo;)
            </span>
            <span className="rounded bg-emerald-500/20 px-2 py-0.5 font-mono text-[10px] text-emerald-200">
              Confirmed
            </span>
          </div>
          <div className="flex items-center justify-between rounded-xl border border-amber-400/25 bg-amber-950/20 px-3.5 py-2.5 text-xs">
            <span className="font-medium text-[#f3f1ee]">
              Design Direction (&ldquo;modern&rdquo;)
            </span>
            <span className="rounded bg-amber-500/20 px-2 py-0.5 font-mono text-[10px] text-amber-200">
              Unclear
            </span>
          </div>
          <div className="flex items-center justify-between rounded-xl border border-white/10 bg-white/[0.03] px-3.5 py-2.5 text-xs">
            <span className="font-medium text-[#d7d4d0]">
              Budget &amp; Target Audience
            </span>
            <span className="rounded bg-white/10 px-2 py-0.5 font-mono text-[10px] text-[#9a9896]">
              Missing
            </span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-[#8d8a8f]">
          Illustrative structured output
        </p>
        <span className="rounded-full border border-amber-400/35 bg-amber-400/10 px-2.5 py-0.5 font-mono text-[10px] font-medium text-amber-200">
          Draft, not agreed
        </span>
      </div>
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        <div className="rounded-xl border border-white/10 bg-[#100f13] p-3">
          <span className="block font-mono text-[10px] uppercase tracking-[0.12em] text-[#8d8a8f]">
            Project Type
          </span>
          <span className="mt-1 block text-xs font-medium text-[#f3f1ee]">
            Website (E-commerce)
          </span>
        </div>
        <div className="rounded-xl border border-white/10 bg-[#100f13] p-3">
          <span className="block font-mono text-[10px] uppercase tracking-[0.12em] text-[#8d8a8f]">
            Payment Gateway
          </span>
          <span className="mt-1 block text-xs font-medium text-[#f3f1ee]">
            online payments
          </span>
        </div>
        <div className="rounded-xl border border-amber-400/25 bg-amber-950/20 p-3">
          <span className="block font-mono text-[10px] uppercase tracking-[0.12em] text-amber-200/80">
            User Authentication
          </span>
          <span className="mt-1 block text-xs font-medium text-amber-200">
            To be confirmed
          </span>
        </div>
        <div className="rounded-xl border border-amber-400/25 bg-amber-950/20 p-3">
          <span className="block font-mono text-[10px] uppercase tracking-[0.12em] text-amber-200/80">
            Budget
          </span>
          <span className="mt-1 block text-xs font-medium text-amber-200">
            To be confirmed
          </span>
        </div>
      </div>
    </div>
  );
}
