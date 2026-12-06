"use client";

import { useEffect, useRef } from "react";

interface FragmentToken {
  seedX: number;
  seedY: number;
  row: number;
  widthFactor: number;
  accent: "stone" | "ember" | "white";
  phaseOffset: number;
  speed: number;
}

const TOKENS: FragmentToken[] = Array.from({ length: 30 }, (_, idx) => ({
  seedX: ((idx * 37) % 100) / 100,
  seedY: ((idx * 61 + 17) % 100) / 100,
  row: idx % 6,
  widthFactor: 0.35 + ((idx * 19) % 55) / 100,
  accent: idx % 7 === 0 ? "ember" : idx % 3 === 0 ? "white" : "stone",
  phaseOffset: idx * 0.42,
  speed: 0.16 + (idx % 5) * 0.028,
}));

export function ClarityCanvas() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let reducedMotion = motionQuery.matches;
    let isVisible = true;
    let rafId = 0;
    let width = 0;
    let height = 0;

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = Math.max(1, rect.width);
      height = Math.max(1, rect.height);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const drawFrame = (timeSec: number, staticMode: boolean) => {
      ctx.clearRect(0, 0, width, height);

      const isDesktop = width >= 900;
      const targetLeft = isDesktop ? width * 0.56 : width * 0.14;
      const targetWidth = isDesktop ? width * 0.34 : width * 0.72;
      const targetTop = isDesktop ? height * 0.25 : height * 0.56;
      const rowHeight = isDesktop ? Math.min(46, height * 0.08) : 28;
      const targetBottom = targetTop + rowHeight * 5;

      // Subtle architectural bracket around destination structure zone
      ctx.save();
      ctx.strokeStyle = "rgba(255, 178, 122, 0.22)";
      ctx.lineWidth = 1;
      const bPadX = 18;
      const bPadY = 22;
      const bracketLen = 14;
      const x0 = targetLeft - bPadX;
      const x1 = targetLeft + targetWidth + bPadX;
      const y0 = targetTop - bPadY;
      const y1 = targetBottom + bPadY;

      ctx.beginPath();
      // Left bracket
      ctx.moveTo(x0 + bracketLen, y0);
      ctx.lineTo(x0, y0);
      ctx.lineTo(x0, y1);
      ctx.lineTo(x0 + bracketLen, y1);
      // Right bracket
      ctx.moveTo(x1 - bracketLen, y0);
      ctx.lineTo(x1, y0);
      ctx.lineTo(x1, y1);
      ctx.lineTo(x1 - bracketLen, y1);
      ctx.stroke();

      // Horizontal baseline guides inside the brief grid
      ctx.strokeStyle = "rgba(255, 255, 255, 0.05)";
      for (let r = 0; r < 6; r++) {
        const ry = targetTop + r * rowHeight;
        ctx.beginPath();
        ctx.moveTo(targetLeft, ry);
        ctx.lineTo(targetLeft + targetWidth, ry);
        ctx.stroke();
      }
      ctx.restore();

      // Flowing requirement bars: scattered drift on left -> crisp aligned bars inside brackets
      for (let i = 0; i < TOKENS.length; i++) {
        const token = TOKENS[i];
        const rawProgress = staticMode
          ? 0.88
          : (timeSec * token.speed + token.phaseOffset * 0.14) % 1;

        // Smooth easing into alignment
        const ease =
          rawProgress < 0.5
            ? 2 * rawProgress * rawProgress
            : 1 - Math.pow(-2 * rawProgress + 2, 2) / 2;

        const startX = isDesktop
          ? width * (0.04 + token.seedX * 0.42)
          : width * (0.08 + token.seedX * 0.8);
        const startY = isDesktop
          ? height * (0.16 + token.seedY * 0.7)
          : height * (0.14 + token.seedY * 0.38);

        const slotOffset = Math.floor(i / 6) * (targetWidth * 0.19);
        const endX = targetLeft + (slotOffset % (targetWidth * 0.72));
        const endY = targetTop + token.row * rowHeight;

        const x = startX + (endX - startX) * ease;
        const y =
          startY +
          (endY - startY) * ease +
          (staticMode ? 0 : Math.sin(timeSec * 1.1 + token.phaseOffset) * (1 - ease) * 10);

        const barWidth = Math.max(16, token.widthFactor * (targetWidth * 0.24));
        const barHeight = 2.5 + ease * 1.5;
        const alpha = 0.12 + ease * 0.52;

        ctx.save();
        ctx.translate(x, y);
        ctx.rotate((1 - ease) * ((i % 2 === 0 ? 1 : -1) * 0.22));

        if (token.accent === "ember") {
          ctx.fillStyle = `rgba(255, 106, 26, ${alpha + 0.18})`;
        } else if (token.accent === "white") {
          ctx.fillStyle = `rgba(243, 241, 238, ${alpha})`;
        } else {
          ctx.fillStyle = `rgba(154, 152, 150, ${alpha})`;
        }

        ctx.beginPath();
        ctx.roundRect(0, -barHeight / 2, barWidth, barHeight, 2);
        ctx.fill();

        if (ease > 0.75) {
          ctx.fillStyle =
            token.accent === "ember"
              ? `rgba(255, 178, 122, ${(ease - 0.75) * 3})`
              : `rgba(243, 241, 238, ${(ease - 0.75) * 2})`;
          ctx.beginPath();
          ctx.arc(-6, 0, 1.6, 0, Math.PI * 2);
          ctx.fill();
        }

        ctx.restore();
      }
    };

    const startTime = performance.now();

    const loop = (now: number) => {
      if (reducedMotion) {
        drawFrame(0, true);
        return;
      }
      if (isVisible) {
        drawFrame((now - startTime) / 1000, false);
      }
      rafId = window.requestAnimationFrame(loop);
    };

    resize();
    if (reducedMotion) {
      drawFrame(0, true);
    } else {
      rafId = window.requestAnimationFrame(loop);
    }

    const resizeObserver =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => {
            resize();
            if (reducedMotion) {
              drawFrame(0, true);
            }
          })
        : null;
    resizeObserver?.observe(canvas);

    const visibilityObserver =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver(
            (entries) => {
              isVisible = entries.some((entry) => entry.isIntersecting);
            },
            { threshold: 0.02 }
          )
        : null;
    visibilityObserver?.observe(canvas);

    const onMotionChange = (event: MediaQueryListEvent) => {
      reducedMotion = event.matches;
      window.cancelAnimationFrame(rafId);
      if (reducedMotion) {
        drawFrame(0, true);
      } else {
        rafId = window.requestAnimationFrame(loop);
      }
    };

    motionQuery.addEventListener("change", onMotionChange);

    return () => {
      window.cancelAnimationFrame(rafId);
      resizeObserver?.disconnect();
      visibilityObserver?.disconnect();
      motionQuery.removeEventListener("change", onMotionChange);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 h-full w-full opacity-90"
    />
  );
}
