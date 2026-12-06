"use client";

import { useEffect, useState } from "react";
import { TransitionLink } from "@/components/providers/TransitionShell";

export function Navbar() {
  const [scrolled, setScrolled] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => {
      setScrolled(window.scrollY > 24);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!menuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [menuOpen]);

  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 transition-[background-color,backdrop-filter,box-shadow] duration-300 ${
        scrolled || menuOpen
          ? "bg-[#0b0a0d]/80 backdrop-blur-md shadow-[inset_0_-1px_0_rgba(255,255,255,0.08)]"
          : "bg-transparent"
      }`}
    >
      <div className="mx-auto flex h-[76px] max-w-7xl items-center justify-between gap-3 px-5 sm:px-10 lg:px-14">
        <a
          href="#top"
          className="group inline-flex shrink-0 items-center gap-2.5 rounded-sm text-[#f3f1ee] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
        >
          <span
            aria-hidden="true"
            className="flex h-7 w-7 items-center justify-center rounded-lg border border-white/15 bg-white/[0.04] sm:h-8 sm:w-8"
          >
            <svg
              viewBox="0 0 20 20"
              fill="none"
              className="h-3.5 w-3.5 sm:h-4 sm:w-4"
            >
              <path
                d="M5 4H3.5A1.5 1.5 0 0 0 2 5.5v9A1.5 1.5 0 0 0 3.5 16H5M15 4h1.5A1.5 1.5 0 0 1 18 5.5v9a1.5 1.5 0 0 1-1.5 1.5H15"
                stroke="#ffb27a"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
              <path
                d="M6.5 8h7M6.5 12h4.5"
                stroke="#f3f1ee"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
            </svg>
          </span>
          <span className="whitespace-nowrap text-[19px] font-semibold leading-none tracking-[-0.025em] sm:text-[20px]">
            Brief<span className="font-serif italic font-normal text-ember-gradient">Ready</span>
          </span>
        </a>

        <nav
          aria-label="Primary"
          className="nav-links hidden items-center gap-10 md:flex"
        >
          <a
            href="#story"
            className="nav-link rounded-sm text-sm font-medium text-[#f3f1ee]/90 transition-opacity duration-200 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
          >
            Transformation
          </a>
          <a
            href="#how-it-works"
            className="nav-link rounded-sm text-sm font-medium text-[#f3f1ee]/90 transition-opacity duration-200 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
          >
            How It Works
          </a>
          <TransitionLink
            href="/workspace"
            className="nav-link rounded-sm text-sm font-medium text-[#f3f1ee]/90 transition-opacity duration-200 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
          >
            Workspace
          </TransitionLink>
        </nav>

        <div className="flex shrink-0 items-center gap-2 sm:gap-3">
          <TransitionLink
            href="/workspace"
            className="btn-ember-gradient inline-flex items-center gap-2.5 rounded-lg px-3.5 py-2 text-xs font-semibold text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] sm:gap-3 sm:px-4 sm:py-2.5 sm:text-sm"
          >
            <span>Start Your Brief</span>
            <span aria-hidden="true" className="h-4 w-px bg-white/35" />
            <svg
              aria-hidden="true"
              viewBox="0 0 14 14"
              fill="none"
              className="cta-arrow h-3.5 w-3.5"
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

          <button
            type="button"
            aria-expanded={menuOpen}
            aria-controls="mobile-nav-drawer"
            aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
            onClick={() => setMenuOpen((prev) => !prev)}
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-white/15 bg-white/[0.06] text-[#f3f1ee] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FF6A1A] md:hidden"
          >
            <svg viewBox="0 0 18 18" fill="none" className="h-4 w-4">
              {menuOpen ? (
                <path
                  d="M4 4l10 10M14 4L4 14"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                />
              ) : (
                <path
                  d="M3 6h12M3 12h12"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                />
              )}
            </svg>
          </button>
        </div>
      </div>

      {menuOpen && (
        <div
          id="mobile-nav-drawer"
          className="border-t border-white/10 bg-[#0b0a0d]/95 px-6 py-5 backdrop-blur-lg md:hidden"
        >
          <div className="flex flex-col gap-4">
            <a
              href="#story"
              onClick={() => setMenuOpen(false)}
              className="rounded-sm text-base font-medium text-[#f3f1ee] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
            >
              Transformation
            </a>
            <a
              href="#how-it-works"
              onClick={() => setMenuOpen(false)}
              className="rounded-sm text-base font-medium text-[#f3f1ee] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
            >
              How It Works
            </a>
            <TransitionLink
              href="/workspace"
              onClick={() => setMenuOpen(false)}
              className="rounded-sm text-base font-medium text-[#ffb27a] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF6A1A]"
            >
              Open Workspace
            </TransitionLink>
          </div>
        </div>
      )}
    </header>
  );
}
