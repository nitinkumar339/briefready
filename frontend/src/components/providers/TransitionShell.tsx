"use client";

import Link, { type LinkProps } from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent,
  type ReactNode,
} from "react";

type CurtainPhase = "idle" | "closing" | "opening";
type CurtainTone = "to-workspace" | "to-intro";

interface NavigateOptions {
  beforeNavigate?: () => void;
}

interface TransitionContextValue {
  phase: CurtainPhase;
  navigateWithCurtain: (href: string, options?: NavigateOptions) => void;
}

const TransitionContext = createContext<TransitionContextValue | null>(null);

const CLOSE_DURATION_MS = 280;
const OPEN_DURATION_MS = 380;
const FAILSAFE_RELEASE_MS = 950;

export function TransitionShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();

  const [phase, setPhase] = useState<CurtainPhase>("idle");
  const [tone, setTone] = useState<CurtainTone>("to-workspace");

  const timersRef = useRef<number[]>([]);
  const pendingPathRef = useRef<string | null>(null);
  const previousPathnameRef = useRef<string>(pathname);

  const clearTimers = useCallback(() => {
    for (const id of timersRef.current) {
      window.clearTimeout(id);
    }
    timersRef.current = [];
  }, []);

  useEffect(() => {
    router.prefetch("/");
    router.prefetch("/workspace");
    return () => clearTimers();
  }, [router, clearTimers]);

  useEffect(() => {
    if (previousPathnameRef.current === pathname) {
      return;
    }
    previousPathnameRef.current = pathname;

    if (pendingPathRef.current === null && phase === "idle") {
      return;
    }

    pendingPathRef.current = null;
    clearTimers();

    const openTimer = window.setTimeout(() => {
      setPhase("opening");
    }, 30);

    const idleTimer = window.setTimeout(() => {
      setPhase("idle");
    }, 30 + OPEN_DURATION_MS);

    timersRef.current.push(openTimer, idleTimer);
  }, [pathname, phase, clearTimers]);

  const navigateWithCurtain = useCallback(
    (href: string, options?: NavigateOptions) => {
      if (href === pathname) {
        options?.beforeNavigate?.();
        return;
      }

      const prefersReducedMotion =
        typeof window !== "undefined" &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;

      if (prefersReducedMotion) {
        options?.beforeNavigate?.();
        router.push(href);
        return;
      }

      clearTimers();
      pendingPathRef.current = href;
      setTone(href.startsWith("/workspace") ? "to-workspace" : "to-intro");
      setPhase("closing");

      const pushTimer = window.setTimeout(() => {
        options?.beforeNavigate?.();
        router.push(href);
      }, CLOSE_DURATION_MS);

      const failsafeTimer = window.setTimeout(() => {
        pendingPathRef.current = null;
        setPhase("opening");
        const finishTimer = window.setTimeout(() => {
          setPhase("idle");
        }, OPEN_DURATION_MS);
        timersRef.current.push(finishTimer);
      }, FAILSAFE_RELEASE_MS);

      timersRef.current.push(pushTimer, failsafeTimer);
    },
    [pathname, router, clearTimers]
  );

  const value = useMemo(
    () => ({ phase, navigateWithCurtain }),
    [phase, navigateWithCurtain]
  );

  return (
    <TransitionContext.Provider value={value}>
      {children}
      {phase !== "idle" && (
        <div
          aria-hidden="true"
          data-phase={phase}
          data-tone={tone}
          className="curtain-overlay fixed inset-0 z-[100] pointer-events-none flex items-center justify-center"
        >
          <div className="curtain-frame flex flex-col items-center gap-3 text-center">
            <span className="font-mono text-[11px] uppercase tracking-[0.26em] text-[#ff6a1a]">
              {tone === "to-workspace" ? "Entering Workspace" : "Returning Home"}
            </span>
            <span className="font-sans text-2xl font-medium tracking-[-0.02em] text-[#f3f1ee]">
              Brief<span className="font-serif italic font-normal text-ember-gradient">Ready</span>
            </span>
            <span className="h-px w-16 bg-gradient-to-r from-transparent via-[#ff6a1a] to-transparent opacity-80" />
          </div>
        </div>
      )}
    </TransitionContext.Provider>
  );
}

interface TransitionLinkProps extends Omit<LinkProps, "onClick"> {
  children: ReactNode;
  className?: string;
  onBeforeNavigate?: () => void;
  onClick?: (event: MouseEvent<HTMLAnchorElement>) => void;
  "aria-label"?: string;
}

export function TransitionLink({
  href,
  children,
  className,
  onBeforeNavigate,
  onClick,
  ...rest
}: TransitionLinkProps) {
  const ctx = useContext(TransitionContext);
  const targetHref = typeof href === "string" ? href : href.pathname ?? "/";

  const handleClick = (event: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(event);
    if (
      event.defaultPrevented ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey ||
      event.button !== 0
    ) {
      return;
    }

    if (ctx) {
      event.preventDefault();
      ctx.navigateWithCurtain(targetHref, {
        beforeNavigate: onBeforeNavigate,
      });
    } else {
      onBeforeNavigate?.();
    }
  };

  return (
    <Link href={href} prefetch onClick={handleClick} className={className} {...rest}>
      {children}
    </Link>
  );
}

export function useRouteTransition() {
  const ctx = useContext(TransitionContext);
  if (!ctx) {
    throw new Error("useRouteTransition must be used within TransitionShell");
  }
  return ctx;
}
