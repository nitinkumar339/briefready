"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { DraftBriefEditor } from "@/components/DraftBriefEditor";
import { FindingsPanel } from "@/components/FindingsPanel";
import { TransitionLink } from "@/components/providers/TransitionShell";
import { QuestionsPanel } from "@/components/QuestionsPanel";
import { useWorkspaceSession } from "@/context/WorkspaceSessionContext";
import { MAX_INPUT_CHARS, TO_BE_CONFIRMED, type AnalysisResult } from "@/types/analysis";

type NavSection = "overview" | "findings" | "questions" | "brief";

const WORKFLOW_STEPS = [
  {
    id: "understand",
    title: "Understand your requirements",
    icon: (
      <svg viewBox="0 0 20 20" fill="none" className="h-[18px] w-[18px] text-[#FF6A1A]">
        <path
          d="M10 3.2L16.5 6.8L10 10.4L3.5 6.8L10 3.2Z"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
        <path
          d="M3.5 10.1L10 13.7L16.5 10.1M3.5 13.4L10 17L16.5 13.4"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    ),
  },
  {
    id: "missing",
    title: "Find missing details",
    icon: (
      <svg viewBox="0 0 20 20" fill="none" className="h-[18px] w-[18px] text-[#FF6A1A]">
        <path
          d="M11 2.8L4.8 11H10L9 17.2L15.2 9H10L11 2.8Z"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
      </svg>
    ),
  },
  {
    id: "brief",
    title: "Create your project brief",
    icon: (
      <svg viewBox="0 0 20 20" fill="none" className="h-[18px] w-[18px] text-[#FF6A1A]">
        <path
          d="M6 3.2H11.8L15.2 6.6V16.8H6V3.2Z"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
        <path
          d="M11.5 3.4V7H15M8 10.2H13M8 13.2H11.5"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </svg>
    ),
  },
] as const;

function buildPlainEnglishSummary(result: AnalysisResult): string {
  const confirmed = result.findings.filter((f) => f.status === "Confirmed");
  const unclearCount = result.findings.filter((f) => f.status === "Unclear").length;
  const missingCount = result.findings.filter((f) => f.status === "Missing").length;
  const conflictCount = result.findings.filter((f) => f.status === "Conflict").length;

  const projectType = result.project_type;
  if (!projectType || projectType.toLowerCase() !== "website") {
    return projectType
      ? `This looks like a ${projectType} project. BriefReady currently creates detailed project briefs for website projects.`
      : "We could not tell what type of project this is from the description. Add a few more details about what you want to build.";
  }

  const parts: string[] = [];
  const brief = result.brief;
  const typeText =
    brief.website_type !== TO_BE_CONFIRMED ? brief.website_type : "website";
  if (brief.target_audience !== TO_BE_CONFIRMED) {
    parts.push(`You are planning a ${typeText} for ${brief.target_audience}.`);
  } else {
    parts.push(`You are planning a ${typeText}.`);
  }

  if (brief.budget !== TO_BE_CONFIRMED && brief.timeline !== TO_BE_CONFIRMED) {
    parts.push(
      `Your target budget is ${brief.budget} with a timeline of ${brief.timeline}.`
    );
  } else if (brief.budget !== TO_BE_CONFIRMED) {
    parts.push(`Your target budget is ${brief.budget}.`);
  } else if (brief.timeline !== TO_BE_CONFIRMED) {
    parts.push(`Your target timeline is ${brief.timeline}.`);
  }

  if (confirmed.length === 0) {
    parts.push(
      "No requirements are fully confirmed yet—review the questions below to clarify key details."
    );
  } else if (conflictCount > 0) {
    parts.push(
      `We understood ${confirmed.length} detail${confirmed.length === 1 ? "" : "s"}, and spotted ${conflictCount} potential conflict${conflictCount === 1 ? "" : "s"} to resolve.`
    );
  } else if (unclearCount + missingCount > 0) {
    parts.push(
      `We understood ${confirmed.length} detail${confirmed.length === 1 ? "" : "s"}, with ${unclearCount + missingCount} remaining items to clarify or fill in.`
    );
  } else {
    parts.push("All tracked project details are understood and ready for your brief.");
  }

  return parts.join(" ");
}

function describeConfidence(projectType: string | null, confidence: number): string {
  const pct = Math.round(confidence * 100);
  if (!projectType) {
    return "Needs a clearer description to identify the project type.";
  }
  if (pct >= 80) {
    return `High match (${pct}% confident this is a ${projectType} project)`;
  }
  if (pct >= 50) {
    return `Moderate match (${pct}% confident this is a ${projectType} project)`;
  }
  return `Low match (${pct}%) — please describe what you are building more clearly`;
}

export function WorkspaceClient() {
  const {
    text,
    setText,
    analyzedText,
    answersById,
    clientAnswers,
    submittedAnswers,
    setClientAnswer,
    retractSubmittedAnswer,
    result,
    isLoading,
    error,
    loadSampleRequest,
    clearSession,
    cancelAnalysis,
    runAnalysis,
    updateFinding,
    dismissFinding,
    updateBrief,
  } = useWorkspaceSession();

  const [activeSection, setActiveSection] = useState<NavSection>("overview");
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const spotlightRef = useRef<HTMLDivElement | null>(null);

  const hasSessionContent =
    Boolean(text) ||
    Boolean(result) ||
    Boolean(error) ||
    submittedAnswers.length > 0 ||
    Object.keys(clientAnswers).length > 0;

  useEffect(() => {
    const root = document.documentElement;
    root.classList.add("workspace-page");
    return () => {
      root.classList.remove("workspace-page");
    };
  }, []);

  useEffect(() => {
    const el = spotlightRef.current;
    if (!el) return;

    const pointerQuery = window.matchMedia("(hover: hover) and (pointer: fine)");
    const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (!pointerQuery.matches || motionQuery.matches) {
      return;
    }

    let targetX = window.innerWidth * 0.5;
    let targetY = window.innerHeight * 0.45;
    let currentX = targetX;
    let currentY = targetY;
    let rafId: number | null = null;
    let isVisible = false;

    const renderFrame = () => {
      const dx = targetX - currentX;
      const dy = targetY - currentY;
      currentX += dx * 0.085;
      currentY += dy * 0.085;

      el.style.transform = `translate3d(${currentX.toFixed(1)}px, ${currentY.toFixed(1)}px, 0) translate(-50%, -50%)`;

      if (Math.abs(dx) > 0.35 || Math.abs(dy) > 0.35) {
        rafId = window.requestAnimationFrame(renderFrame);
      } else {
        rafId = null;
      }
    };

    const onPointerMove = (event: PointerEvent) => {
      if (event.pointerType && event.pointerType !== "mouse") {
        return;
      }
      targetX = event.clientX;
      targetY = event.clientY;
      if (!isVisible) {
        currentX = targetX;
        currentY = targetY;
        el.style.transform = `translate3d(${currentX.toFixed(1)}px, ${currentY.toFixed(1)}px, 0) translate(-50%, -50%)`;
        el.style.opacity = "1";
        isVisible = true;
      }
      if (rafId === null) {
        rafId = window.requestAnimationFrame(renderFrame);
      }
    };

    const hideSpotlight = () => {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
      if (isVisible) {
        el.style.opacity = "0";
        isVisible = false;
      }
    };

    const onMotionOrPointerChange = () => {
      if (!pointerQuery.matches || motionQuery.matches) {
        hideSpotlight();
      }
    };

    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("blur", hideSpotlight);
    document.addEventListener("mouseleave", hideSpotlight);
    pointerQuery.addEventListener("change", onMotionOrPointerChange);
    motionQuery.addEventListener("change", onMotionOrPointerChange);

    return () => {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
      }
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("blur", hideSpotlight);
      document.removeEventListener("mouseleave", hideSpotlight);
      pointerQuery.removeEventListener("change", onMotionOrPointerChange);
      motionQuery.removeEventListener("change", onMotionOrPointerChange);
    };
  }, []);

  const hasUnanalyzedEdits =
    Boolean(result) && text.trim() !== analyzedText;
  const nearCharLimit = text.length >= MAX_INPUT_CHARS * 0.9;
  const uniqueWarnings = result ? Array.from(new Set(result.warnings)) : [];

  const stats = useMemo(() => {
    if (!result) return null;
    const total = result.findings.length;
    const confirmed = result.findings.filter((f) => f.status === "Confirmed").length;
    const pct = total > 0 ? Math.round((confirmed / total) * 100) : 0;
    return { total, confirmed, pct };
  }, [result]);

  const handleAnalyzeClick = () => {
    if (!text.trim()) {
      textareaRef.current?.focus();
    }
    runAnalysis(false);
  };

  const scrollToSection = (section: NavSection, elementId: string) => {
    setActiveSection(section);
    const target = document.getElementById(elementId);
    if (target) {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const handleNewBrief = () => {
    clearSession();
    setActiveSection("overview");
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const navTabClass = (section: NavSection, enabled: boolean) => {
    const isActive = activeSection === section && enabled;
    if (isActive) {
      return "inline-flex shrink-0 items-center gap-2 rounded-full border border-[#FF6A1A]/75 bg-[#1B100A] px-4 py-1.5 text-[13px] font-medium text-[#FFFFFF] shadow-[0_0_16px_rgba(255,106,26,0.24)] transition-colors hover:border-[#FF6A1A] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]";
    }
    return "inline-flex shrink-0 items-center gap-2 rounded-full px-3 py-1.5 text-[13.5px] font-medium text-[#D8D3D0] transition-colors hover:text-[#FFFFFF] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:text-[#BCB6B2]/55";
  };

  return (
    <main className="relative min-h-screen overflow-x-clip bg-[#0B0A0D] text-[#FFFFFF]">
      {/* Subtle mouse-following orange ambient spotlight behind content */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 overflow-hidden select-none"
      >
        <div
          ref={spotlightRef}
          className="workspace-ambient-spotlight absolute left-0 top-0 h-[520px] w-[520px] rounded-full opacity-0"
          style={{
            background:
              "radial-gradient(circle at center, rgba(255, 106, 26, 0.075) 0%, rgba(255, 106, 26, 0.025) 42%, transparent 72%)",
          }}
        />
      </div>

      {/* Original viewport-edge orange ambient ribbons */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-y-0 left-0 z-0 hidden w-[19vw] max-w-[300px] overflow-hidden select-none lg:block"
      >
        <svg
          viewBox="0 0 320 900"
          preserveAspectRatio="none"
          className="workspace-ribbon-left h-full w-full"
        >
          <defs>
            <radialGradient id="leftTopBloom" cx="0%" cy="22%" r="75%">
              <stop offset="0%" stopColor="#FF6A1A" stopOpacity="0.34" />
              <stop offset="48%" stopColor="#FF5208" stopOpacity="0.12" />
              <stop offset="100%" stopColor="#FF5208" stopOpacity="0" />
            </radialGradient>
            <radialGradient id="leftBottomBloom" cx="0%" cy="92%" r="65%">
              <stop offset="0%" stopColor="#FF6A1A" stopOpacity="0.32" />
              <stop offset="50%" stopColor="#FF5208" stopOpacity="0.11" />
              <stop offset="100%" stopColor="#FF5208" stopOpacity="0" />
            </radialGradient>
            <linearGradient id="leftRibbonWash" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#FF7A29" stopOpacity="0.78" />
              <stop offset="52%" stopColor="#FF5A0A" stopOpacity="0.36" />
              <stop offset="100%" stopColor="#FF5A0A" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="leftRibbonCore" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#FFD7A3" stopOpacity="0.96" />
              <stop offset="32%" stopColor="#FF882E" stopOpacity="0.88" />
              <stop offset="70%" stopColor="#FF5A0A" stopOpacity="0.38" />
              <stop offset="100%" stopColor="#FF5A0A" stopOpacity="0" />
            </linearGradient>
            <filter id="leftRibbonOuterGlow" x="-40%" y="-20%" width="180%" height="140%">
              <feGaussianBlur stdDeviation="20" />
            </filter>
            <filter id="leftRibbonSoftGlow" x="-25%" y="-15%" width="150%" height="130%">
              <feGaussianBlur stdDeviation="7" />
            </filter>
            <filter id="leftRibbonCoreGlow" x="-20%" y="-15%" width="140%" height="130%">
              <feGaussianBlur stdDeviation="2.2" />
            </filter>
          </defs>
          <rect x="0" y="0" width="320" height="460" fill="url(#leftTopBloom)" />
          <rect x="0" y="540" width="320" height="360" fill="url(#leftBottomBloom)" />
          <g filter="url(#leftRibbonOuterGlow)" opacity="0.72">
            <path
              d="M -16 88 C 68 175, 148 242, 272 316 C 142 276, 48 228, -16 186 Z"
              fill="url(#leftRibbonWash)"
            />
            <path
              d="M -16 695 C 62 762, 134 832, 232 912 L 104 912 C 48 854, 12 812, -16 782 Z"
              fill="url(#leftRibbonWash)"
            />
          </g>
          <g filter="url(#leftRibbonSoftGlow)" opacity="0.85">
            <path
              d="M -12 122 C 62 192, 138 250, 250 312 C 134 274, 52 232, -12 184 Z"
              fill="url(#leftRibbonWash)"
            />
            <path
              d="M -12 720 C 58 780, 124 840, 208 910 L 122 910 C 62 856, 18 810, -12 772 Z"
              fill="url(#leftRibbonWash)"
            />
          </g>
          <g filter="url(#leftRibbonCoreGlow)" className="workspace-ribbon-core">
            <path
              d="M -10 174 C 54 226, 126 272, 228 310 C 124 278, 50 236, -10 192 Z"
              fill="url(#leftRibbonCore)"
            />
            <path
              d="M -10 738 C 56 796, 116 850, 184 908 C 112 858, 52 806, -10 756 Z"
              fill="url(#leftRibbonCore)"
            />
          </g>
        </svg>
      </div>

      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-y-0 right-0 z-0 hidden w-[19vw] max-w-[300px] overflow-hidden select-none lg:block"
      >
        <svg
          viewBox="0 0 320 900"
          preserveAspectRatio="none"
          className="workspace-ribbon-right h-full w-full"
        >
          <defs>
            <radialGradient id="rightTopBloom" cx="100%" cy="22%" r="75%">
              <stop offset="0%" stopColor="#FF6A1A" stopOpacity="0.36" />
              <stop offset="48%" stopColor="#FF5208" stopOpacity="0.13" />
              <stop offset="100%" stopColor="#FF5208" stopOpacity="0" />
            </radialGradient>
            <radialGradient id="rightBottomBloom" cx="100%" cy="92%" r="65%">
              <stop offset="0%" stopColor="#FF6A1A" stopOpacity="0.32" />
              <stop offset="50%" stopColor="#FF5208" stopOpacity="0.11" />
              <stop offset="100%" stopColor="#FF5208" stopOpacity="0" />
            </radialGradient>
            <linearGradient id="rightRibbonWash" x1="100%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="#FF7A29" stopOpacity="0.8" />
              <stop offset="52%" stopColor="#FF5A0A" stopOpacity="0.38" />
              <stop offset="100%" stopColor="#FF5A0A" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="rightRibbonCore" x1="100%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="#FFD7A3" stopOpacity="0.98" />
              <stop offset="32%" stopColor="#FF882E" stopOpacity="0.9" />
              <stop offset="70%" stopColor="#FF5A0A" stopOpacity="0.4" />
              <stop offset="100%" stopColor="#FF5A0A" stopOpacity="0" />
            </linearGradient>
            <filter id="rightRibbonOuterGlow" x="-80%" y="-20%" width="180%" height="140%">
              <feGaussianBlur stdDeviation="20" />
            </filter>
            <filter id="rightRibbonSoftGlow" x="-50%" y="-15%" width="150%" height="130%">
              <feGaussianBlur stdDeviation="7" />
            </filter>
            <filter id="rightRibbonCoreGlow" x="-40%" y="-15%" width="140%" height="130%">
              <feGaussianBlur stdDeviation="2.2" />
            </filter>
          </defs>
          <rect x="0" y="0" width="320" height="460" fill="url(#rightTopBloom)" />
          <rect x="0" y="540" width="320" height="360" fill="url(#rightBottomBloom)" />
          <g filter="url(#rightRibbonOuterGlow)" opacity="0.75">
            <path
              d="M 336 82 C 254 180, 178 258, 56 338 C 174 288, 258 228, 336 176 Z"
              fill="url(#rightRibbonWash)"
            />
            <path
              d="M 336 692 C 258 762, 186 832, 88 912 L 216 912 C 272 854, 308 812, 336 782 Z"
              fill="url(#rightRibbonWash)"
            />
          </g>
          <g filter="url(#rightRibbonSoftGlow)" opacity="0.86">
            <path
              d="M 332 108 C 258 194, 188 262, 74 334 C 180 282, 260 226, 332 164 Z"
              fill="url(#rightRibbonWash)"
            />
            <path
              d="M 332 152 C 248 220, 184 282, 92 368 C 188 302, 258 244, 332 184 Z"
              fill="url(#rightRibbonWash)"
            />
            <path
              d="M 332 718 C 262 778, 196 840, 112 910 L 198 910 C 258 856, 302 810, 332 772 Z"
              fill="url(#rightRibbonWash)"
            />
          </g>
          <g filter="url(#rightRibbonCoreGlow)" className="workspace-ribbon-core">
            <path
              d="M 330 144 C 252 214, 184 276, 98 354 C 186 286, 254 226, 330 162 Z"
              fill="url(#rightRibbonCore)"
            />
            <path
              d="M 330 738 C 264 796, 204 850, 136 908 C 208 858, 268 806, 330 756 Z"
              fill="url(#rightRibbonCore)"
            />
          </g>
        </svg>
      </div>

      {/* Original Header Proportions & Character */}
      <header className="sticky top-0 z-30 border-b border-white/[0.08] bg-[#0B0A0D]/92 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1380px] flex-wrap items-center justify-between gap-4 px-5 py-4 sm:px-10">
          <div className="flex items-baseline gap-3">
            <TransitionLink
              href="/"
              className="text-[20px] font-semibold leading-none tracking-[-0.02em] text-[#FFFFFF] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
            >
              Brief
              <span className="font-serif italic font-normal text-[#FF6A1A]">
                Ready
              </span>
            </TransitionLink>
            <span className="font-mono text-[11px] uppercase tracking-[0.22em] text-[#B3ACA9]">
              Workspace
            </span>
          </div>

          <nav
            aria-label="Workspace navigation"
            className="order-3 flex w-full items-center gap-2 overflow-x-auto pb-1 sm:order-2 sm:w-auto sm:gap-5 sm:pb-0 md:gap-8"
          >
            <button
              type="button"
              onClick={() => scrollToSection("overview", "workspace-overview")}
              className={navTabClass("overview", true)}
            >
              <svg viewBox="0 0 16 16" fill="none" className="h-3.5 w-3.5 text-[#FF6A1A]">
                <path
                  d="M2.5 7.2L8 2.7L13.5 7.2V13.2H9.8V9.5H6.2V13.2H2.5V7.2Z"
                  stroke="currentColor"
                  strokeWidth="1.35"
                  strokeLinejoin="round"
                />
              </svg>
              <span>Overview</span>
            </button>

            <button
              type="button"
              onClick={() => scrollToSection("findings", "workspace-findings")}
              disabled={!result}
              className={navTabClass("findings", Boolean(result))}
            >
              <svg viewBox="0 0 16 16" fill="none" className="h-3.5 w-3.5">
                <path
                  d="M3 13V9.5M6.3 13V6.5M9.7 13V4M13 13V7.8"
                  stroke="currentColor"
                  strokeWidth="1.35"
                  strokeLinecap="round"
                />
              </svg>
              <span>Findings</span>
            </button>

            <button
              type="button"
              onClick={() => scrollToSection("questions", "workspace-questions")}
              disabled={!result}
              className={navTabClass("questions", Boolean(result))}
            >
              <svg viewBox="0 0 16 16" fill="none" className="h-3.5 w-3.5">
                <path
                  d="M3 3.5H13V10.8H6.8L3.8 13V10.8H3V3.5Z"
                  stroke="currentColor"
                  strokeWidth="1.35"
                  strokeLinejoin="round"
                />
              </svg>
              <span>Questions</span>
            </button>

            <button
              type="button"
              onClick={() => scrollToSection("brief", "workspace-brief")}
              disabled={!result}
              className={navTabClass("brief", Boolean(result))}
            >
              <svg viewBox="0 0 16 16" fill="none" className="h-3.5 w-3.5">
                <path
                  d="M4.2 2.5H9.8L12.5 5.2V13.5H4.2V2.5Z"
                  stroke="currentColor"
                  strokeWidth="1.35"
                  strokeLinejoin="round"
                />
                <path
                  d="M6.3 8H10.3M6.3 10.5H9"
                  stroke="currentColor"
                  strokeWidth="1.35"
                  strokeLinecap="round"
                />
              </svg>
              <span>Brief</span>
            </button>
          </nav>

          <button
            type="button"
            onClick={handleNewBrief}
            disabled={isLoading}
            className={`order-2 inline-flex shrink-0 items-center gap-1.5 rounded-full bg-[#FF6A1A] px-5 py-2 text-[13px] font-semibold text-white shadow-[0_0_24px_rgba(255,106,26,0.45)] transition-[transform,background-color,box-shadow,opacity] duration-300 ease-out hover:-translate-y-[1px] hover:bg-[#E5531B] hover:shadow-[0_4px_28px_rgba(255,106,26,0.55)] active:translate-y-0 active:scale-[0.985] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-65 disabled:hover:translate-y-0 sm:order-3 ${
              hasSessionContent ? "cursor-pointer" : "cursor-default"
            }`}
          >
            <span aria-hidden="true" className="text-sm leading-none">
              +
            </span>
            <span>New Brief</span>
          </button>
        </div>
      </header>

      {/* Main Content Container matching original 1180px width */}
      <div className="relative z-10 mx-auto max-w-[1180px] px-5 pb-16 pt-10 sm:px-10 sm:pt-14">
        <section
          id="workspace-overview"
          aria-labelledby="prompt-heading"
          className="w-full scroll-mt-24"
        >
          {/* Centered Editorial Serif Display Heading */}
          <h1
            id="prompt-heading"
            className="text-center font-serif text-[clamp(2.75rem,4.5vw,4.15rem)] leading-[1.06] tracking-[-0.005em] text-[#FFFFFF]"
          >
            What are you planning to{" "}
            <span className="italic text-[#FF6A1A]">build?</span>
          </h1>
          <p className="mx-auto mt-3 max-w-2xl text-center text-[15px] leading-relaxed text-[#B9B3B0] sm:text-base">
            Describe your idea in your own words. We&apos;ll help you turn it
            into a clear project brief.
          </p>

          {/* Compact Three-Step Workflow Row matching original pill proportions */}
          <ol className="mx-auto mt-7 grid max-w-[920px] grid-cols-1 gap-4 sm:grid-cols-3 sm:gap-5">
            {WORKFLOW_STEPS.map((card) => (
              <li
                key={card.id}
                className="flex items-center justify-center gap-3.5 rounded-xl border border-white/[0.08] bg-[#131115]/95 px-5 py-3.5 sm:justify-start sm:px-5"
              >
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[#FF6A1A]/25 bg-[#FF6A1A]/12">
                  {card.icon}
                </span>
                <span className="text-[14.5px] font-medium text-[#F5F2F0]">
                  {card.title}
                </span>
              </li>
            ))}
          </ol>

          {/* Original Unified Glowing Input Panel */}
          <div className="relative mt-8">
            <div
              aria-hidden="true"
              className="workspace-panel-glow pointer-events-none absolute -inset-[1px] rounded-2xl shadow-[0_0_32px_rgba(255,106,26,0.28),0_0_68px_rgba(255,106,26,0.12)]"
            />
            <div className="relative flex min-h-[268px] flex-col justify-between overflow-hidden rounded-2xl border border-[#FF6A1A]/80 bg-[#121014]/95 shadow-[inset_0_0_24px_rgba(255,106,26,0.04)] transition-[border-color,box-shadow] duration-300 ease-out focus-within:border-[#FF6A1A] focus-within:shadow-[0_0_38px_rgba(255,106,26,0.38),inset_0_0_24px_rgba(255,106,26,0.06)]">
              <label htmlFor="project-request" className="sr-only">
                Project description
              </label>
              <textarea
                ref={textareaRef}
                id="project-request"
                rows={6}
                maxLength={MAX_INPUT_CHARS}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Example: I want to build a cab booking website where customers can book rides, track drivers, and pay online..."
                className="min-h-[192px] w-full flex-1 resize-y rounded-t-2xl border-0 bg-transparent px-6 pt-6 pb-3 text-[16px] leading-[1.65] text-[#FFFFFF] placeholder:text-[#A29C99] outline-none sm:px-7 sm:text-[17px]"
              />

              {/* Footer Controls */}
              <div className="flex flex-wrap items-center justify-between gap-4 px-6 pt-2 pb-5 sm:px-7">
                <div className="flex flex-wrap items-center gap-5 text-[13px] text-[#CECAC7] sm:gap-6">
                  <span
                    className={`inline-flex items-center gap-2 font-mono text-[12.5px] tabular-nums ${
                      nearCharLimit ? "font-medium text-[#FF6A1A]" : "text-[#CECAC7]"
                    }`}
                  >
                    {text.length} / {MAX_INPUT_CHARS}
                  </span>

                  <span aria-hidden="true" className="h-4 w-px bg-white/15" />

                  <button
                    type="button"
                    onClick={() => loadSampleRequest()}
                    disabled={isLoading}
                    className="inline-flex items-center gap-2 text-[13px] font-medium text-[#DCD7D4] transition-colors duration-200 hover:text-[#FFFFFF] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <span>Try an example</span>
                  </button>
                </div>

                <button
                  type="button"
                  onClick={handleAnalyzeClick}
                  disabled={isLoading}
                  className="workspace-analyze-btn group inline-flex w-full items-center justify-center gap-2.5 rounded-full bg-[#FF6A1A] px-7 py-2.5 text-[14px] font-semibold text-white shadow-[0_0_26px_rgba(255,106,26,0.45)] transition-[transform,background-color,box-shadow,opacity] duration-300 ease-out hover:-translate-y-[1px] hover:bg-[#E5531B] hover:shadow-[0_4px_32px_rgba(255,106,26,0.58)] active:translate-y-0 active:scale-[0.985] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] disabled:cursor-not-allowed disabled:opacity-75 disabled:hover:translate-y-0 sm:w-auto"
                >
                  {isLoading ? (
                    <>
                      <svg
                        viewBox="0 0 16 16"
                        fill="none"
                        aria-hidden="true"
                        className="workspace-spinner h-4 w-4 text-white"
                      >
                        <circle
                          cx="8"
                          cy="8"
                          r="5.5"
                          stroke="currentColor"
                          strokeOpacity="0.28"
                          strokeWidth="1.8"
                        />
                        <path
                          d="M8 2.5A5.5 5.5 0 0 1 13.5 8"
                          stroke="currentColor"
                          strokeWidth="1.8"
                          strokeLinecap="round"
                        />
                      </svg>
                      <span>Analyzing...</span>
                    </>
                  ) : (
                    <>
                      <span>Analyze My Project</span>
                      <span
                        aria-hidden="true"
                        className="inline-block transition-transform duration-300 ease-out group-hover:translate-x-0.5"
                      >
                        →
                      </span>
                    </>
                  )}
                </button>
              </div>

              {/* Integrated Loading Tray inside the input panel (zero layout jump) */}
              {isLoading && (
                <div
                  role="status"
                  aria-live="polite"
                  className="border-t border-white/[0.08] bg-[#161217]/95 px-6 py-3.5 sm:px-7"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="text-xs font-medium text-[#E6E0DC] sm:text-sm">
                      Reviewing your project description and identifying key details…
                    </p>
                    <button
                      type="button"
                      onClick={cancelAnalysis}
                      className="rounded-full border border-white/15 px-3 py-1 text-xs text-[#B9B3B0] transition-colors hover:border-rose-400/50 hover:text-rose-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A]"
                    >
                      Cancel
                    </button>
                  </div>
                  <div
                    aria-hidden="true"
                    className="mt-2.5 h-[2px] w-full overflow-hidden rounded-full bg-white/10"
                  >
                    <div className="workspace-progress-bar h-full rounded-full bg-gradient-to-r from-[#FF6A1A] to-[#E5531B]" />
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Helpful Hint */}
          <p className="mt-3.5 text-center text-[13px] leading-relaxed text-[#B9B3B0]/85 sm:text-left">
            Include your goals, features, budget, timeline, or anything else you
            already know. It&apos;s okay if you don&apos;t have all the answers yet.
          </p>

          {hasUnanalyzedEdits && (
            <p className="mt-2 text-center font-mono text-[11px] text-[#FF6A1A] sm:text-left">
              You edited your description — click &ldquo;Analyze My Project&rdquo;
              to refresh your review below.
            </p>
          )}

          {/* Accessible Error Banner */}
          {error && (
            <div
              role="alert"
              className="workspace-enter mt-5 border-l-2 border-rose-400 bg-rose-950/30 py-2.5 pl-4 pr-3 text-sm text-rose-200"
            >
              <strong className="font-semibold text-white">
                Something went wrong:
              </strong>{" "}
              {error}
            </div>
          )}
        </section>

        {/* Analysis Output (Original Editorial Proportions) */}
        {result && stats && (
          <div className="workspace-enter mt-14 space-y-12">
            {/* Editorial Project Summary Strip */}
            <section
              aria-labelledby="understanding-heading"
              className="border-y border-white/[0.1] py-6"
            >
              <div className="flex flex-wrap items-start justify-between gap-8">
                <div className="min-w-0 max-w-2xl">
                  <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-[#FF6A1A]">
                    Project Summary
                  </span>
                  <h2
                    id="understanding-heading"
                    className="mt-1 font-serif text-2xl leading-tight text-[#FFFFFF] sm:text-3xl"
                  >
                    What have we understood about your project?
                  </h2>
                  <p className="mt-2.5 text-sm leading-relaxed text-[#D8D3D0] sm:text-[15px]">
                    {buildPlainEnglishSummary(result)}
                  </p>
                </div>

                <div className="flex flex-wrap items-start gap-6 sm:gap-8">
                  <div>
                    <span className="block font-mono text-[11px] uppercase tracking-[0.14em] text-[#B9B3B0]">
                      Project Type
                    </span>
                    <span className="mt-1 block text-base font-semibold text-[#FFFFFF]">
                      {result.project_type ?? "Not yet clear"}
                    </span>
                    <span className="mt-1 block max-w-[240px] text-xs leading-relaxed text-[#B9B3B0]">
                      {describeConfidence(
                        result.project_type,
                        result.classification_confidence
                      )}
                    </span>
                  </div>

                  {stats.total > 0 && (
                    <>
                      <div className="hidden h-12 w-px bg-white/15 sm:block" aria-hidden="true" />
                      <div className="min-w-[160px]">
                        <span className="block font-mono text-[11px] uppercase tracking-[0.14em] text-[#B9B3B0]">
                          Brief Readiness
                        </span>
                        <span className="mt-1 block font-mono text-base font-semibold tabular-nums text-[#FFFFFF]">
                          {stats.confirmed} of {stats.total} understood
                        </span>
                        <div
                          aria-hidden="true"
                          className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/10"
                        >
                          <div
                            className="h-full rounded-full bg-[#FF6A1A] transition-all duration-300"
                            style={{ width: `${stats.pct}%` }}
                          />
                        </div>
                      </div>
                    </>
                  )}
                </div>
              </div>

              {uniqueWarnings.length > 0 && (
                <div className="mt-5 border-l-2 border-amber-400/75 pl-4 text-xs leading-relaxed text-amber-200/90">
                  <strong className="font-mono text-[11px] uppercase tracking-[0.14em] text-amber-300">
                    Notes from the review
                  </strong>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4">
                    {uniqueWarnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>

            {/* Findings & Clarification Questions */}
            <div className="grid grid-cols-1 gap-10 lg:grid-cols-12 lg:gap-12">
              <div
                id="workspace-findings"
                className="min-w-0 scroll-mt-24 lg:col-span-7"
              >
                <FindingsPanel
                  findings={result.findings}
                  originalText={analyzedText}
                  answersById={answersById}
                  onUpdateFinding={updateFinding}
                  onDismissFinding={dismissFinding}
                />
              </div>
              <div
                id="workspace-questions"
                className="min-w-0 scroll-mt-24 space-y-6 lg:col-span-5"
              >
                <QuestionsPanel
                  questions={result.questions}
                  clientAnswers={clientAnswers}
                  submittedAnswers={submittedAnswers}
                  onAnswerChange={setClientAnswer}
                  onRetractAnswer={retractSubmittedAnswer}
                  onRerunAnalysis={() => runAnalysis(true)}
                  isLoading={isLoading}
                />
              </div>
            </div>

            {/* Editable Final Project Brief */}
            <div id="workspace-brief" className="scroll-mt-24">
              <DraftBriefEditor
                brief={result.brief}
                questions={result.questions}
                onChange={updateBrief}
              />
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
