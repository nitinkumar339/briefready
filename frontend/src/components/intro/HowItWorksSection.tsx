"use client";

import { useRef, type PointerEvent, type ReactNode } from "react";
import { useInView } from "@/hooks/useInView";

interface ProcessStep {
  num: string;
  title: string;
  description: string;
  visual: ReactNode;
}

const PROCESS_STEPS: ProcessStep[] = [
  {
    num: "01",
    title: "Share the request.",
    description:
      "Paste raw client emails, chat transcripts, or discovery call notes up to 5,000 characters. Requests remain strictly in memory with no database storage.",
    visual: (
      <div className="flex h-full flex-col justify-between p-4 font-mono text-[11px] text-[#9a9896]">
        <div className="flex items-center justify-between border-b border-white/10 pb-2">
          <span>RAW INPUT</span>
          <span className="text-[#ffb27a]">0 / 5000 chars</span>
        </div>
        <div className="space-y-2 py-3">
          <div className="h-2 w-4/5 rounded bg-white/15" />
          <div className="h-2 w-full rounded bg-white/10" />
          <div className="h-2 w-3/5 rounded bg-[#ff6a1a]/30" />
        </div>
        <span className="text-[10px] text-[#8d8a8f]">In-memory session</span>
      </div>
    ),
  },
  {
    num: "02",
    title: "Analyze the requirements.",
    description:
      "Classify project type, select relevant scope parameters, and extract statements anchored to verbatim quotes with exact character offsets.",
    visual: (
      <div className="flex h-full flex-col justify-between p-4 font-mono text-[11px] text-[#9a9896]">
        <div className="flex items-center justify-between border-b border-white/10 pb-2">
          <span>EVIDENCE CHECK</span>
          <span className="text-emerald-300">Quote verified</span>
        </div>
        <div className="rounded border border-amber-300/25 bg-amber-300/10 px-2.5 py-2 text-[10px] text-amber-200">
          &ldquo;...exact client quote...&rdquo;
          <span className="mt-1 block text-amber-300/70">chars 42–67</span>
        </div>
        <span className="text-[10px] text-[#8d8a8f]">Zero fabricated quotes</span>
      </div>
    ),
  },
  {
    num: "03",
    title: "Resolve missing information.",
    description:
      "Review deterministic conflicts and vague wording, edit or dismiss findings directly, and re-run validation once your client answers open questions.",
    visual: (
      <div className="flex h-full flex-col justify-between p-4 font-mono text-[11px] text-[#9a9896]">
        <div className="flex items-center justify-between border-b border-white/10 pb-2">
          <span>OPEN CLARIFICATIONS</span>
          <span className="text-rose-300">Blocker</span>
        </div>
        <div className="space-y-1.5 py-2">
          <div className="rounded border border-white/10 bg-white/[0.04] px-2 py-1 text-[10px] text-[#d7d4d0]">
            Static site vs customer login?
          </div>
          <div className="rounded border border-[#ff6a1a]/35 bg-[#ff6a1a]/10 px-2 py-1 text-[10px] text-[#ffb27a]">
            + Client reply → Re-run
          </div>
        </div>
        <span className="text-[10px] text-[#8d8a8f]">Rule-checked validation</span>
      </div>
    ),
  },
  {
    num: "04",
    title: "Generate the project brief.",
    description:
      "Work inside an editable Draft, not agreed brief where only confirmed requirements populate scope and unresolved gaps remain To be confirmed.",
    visual: (
      <div className="flex h-full flex-col justify-between p-4 font-mono text-[11px] text-[#9a9896]">
        <div className="flex items-center justify-between border-b border-white/10 pb-2">
          <span>PROJECT BRIEF</span>
          <span className="text-[#ffb27a]">Draft, not agreed</span>
        </div>
        <div className="grid grid-cols-2 gap-1.5 py-2 text-[10px]">
          <div className="rounded bg-white/[0.06] px-2 py-1 text-[#f3f1ee]">
            Scope ✓
          </div>
          <div className="rounded bg-amber-400/15 px-2 py-1 text-amber-200">
            Budget: TBC
          </div>
        </div>
        <span className="text-[10px] text-[#8d8a8f]">Ready for client sign-off</span>
      </div>
    ),
  },
];

function StepCard({ step, delayMs }: { step: ProcessStep; delayMs: number }) {
  const { ref, inView } = useInView<HTMLElement>({ threshold: 0.14 });
  const rafRef = useRef<number>(0);

  const handlePointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (event.pointerType !== "mouse") return;
    const target = event.currentTarget;
    const clientX = event.clientX;
    const clientY = event.clientY;
    if (rafRef.current) return;

    rafRef.current = window.requestAnimationFrame(() => {
      rafRef.current = 0;
      const rect = target.getBoundingClientRect();
      target.style.setProperty("--mx", `${clientX - rect.left}px`);
      target.style.setProperty("--my", `${clientY - rect.top}px`);
    });
  };

  return (
    <article
      ref={ref}
      data-in={inView ? "true" : "false"}
      style={{ transitionDelay: `${delayMs}ms` }}
      className="reveal-up"
    >
      <div
        onPointerMove={handlePointerMove}
        className="spotlight-card card-frame rounded-[24px]"
      >
        <div className="spotlight-glow rounded-[24px]" />
        <div className="spotlight-edge rounded-[24px]" />

        <div className="card-frame-inner relative z-[1] grid grid-cols-1 items-center gap-6 rounded-[23px] p-6 sm:grid-cols-[minmax(0,1fr)_230px] sm:p-7">
          <div>
            <span className="block font-serif text-5xl italic leading-none tracking-[-0.02em] text-[#f3f1ee]/20">
              {step.num}
            </span>
            <h3 className="mt-3 text-xl font-medium tracking-[-0.02em] text-[#f3f1ee] sm:text-2xl">
              {step.title}
            </h3>
            <p className="mt-2.5 text-sm leading-[1.65] text-[#9a9896]">
              {step.description}
            </p>
          </div>

          <div className="bg-dot-matrix h-[170px] rounded-2xl border border-white/[0.08] bg-[#0f0e12]">
            {step.visual}
          </div>
        </div>
      </div>
    </article>
  );
}

export function HowItWorksSection() {
  return (
    <section
      id="how-it-works"
      aria-labelledby="how-it-works-heading"
      className="border-t border-white/[0.08] bg-[#0b0a0d] py-24 sm:py-32"
    >
      <div className="mx-auto max-w-7xl px-6 sm:px-10 lg:px-14">
        <div className="grid grid-cols-1 gap-12 lg:grid-cols-[minmax(0,0.82fr)_minmax(0,1.18fr)] lg:gap-16">
          <div className="lg:sticky lg:top-28 lg:self-start">
            <p className="font-mono text-xs uppercase tracking-[0.22em] text-[#ff6a1a]">
              How It Works
            </p>
            <h2
              id="how-it-works-heading"
              className="mt-4 text-[clamp(2.35rem,4.6vw,4.25rem)] font-medium leading-[1.02] tracking-[-0.03em] text-[#f3f1ee]"
            >
              Four steps from
              <span className="block font-serif italic font-normal text-ember-gradient pr-[0.05em]">
                request to brief.
              </span>
            </h2>
            <p className="mt-6 max-w-md text-base leading-[1.65] text-[#9a9896]">
              Built for freelancers and small product teams: every finding cites
              verbatim client phrasing, flags missing decisions honestly, and
              keeps final scope judgment in human hands.
            </p>
          </div>

          <div className="space-y-5">
            {PROCESS_STEPS.map((step, idx) => (
              <StepCard key={step.num} step={step} delayMs={idx * 70} />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
