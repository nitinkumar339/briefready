"use client";

import { useEffect, useRef } from "react";

interface Vec2 {
  x: number;
  y: number;
}

interface FollowLine {
  points: Vec2[];
  offset: Vec2;
  velocity: Vec2;
  spring: number;
  friction: number;
  coreRgb: string;
  tipRgb: string;
}

const NUM_LINES = 4;
const NUM_POINTS = 20;
const TAIL_LERP = 0.9;
const TAPER_EDGE = 0.1;
const CURSOR_CLASS = "has-navigate-cursor";
const INTERACTIVE_SELECTOR = 'a, button, [role="button"], summary';
const TEXT_INPUT_SELECTOR = "input, textarea, select";

// Navigate icon silhouette matching Flaticon navigate_8088571 (up-left rounded dart)
const NAV_VERTICES: Vec2[] = [
  { x: 0.4, y: 0.4 },   // Nose tip (top-left pointer hotspot)
  { x: 19.6, y: 7.0 },  // Upper-right wingtip
  { x: 11.0, y: 11.0 }, // Rear concave notch
  { x: 7.0, y: 19.6 },  // Lower wingtip
];
const NAV_RADII = [2.2, 2.1, 2.8, 2.1];

// BriefReady warm ivory, champagne, and muted amber palette; anchors sit along rear wings/notch
const LINE_SPECS = [
  {
    anchor: { x: 13.8, y: 7.5 },
    spring: 0.076,
    friction: 0.81,
    coreRgb: "243, 241, 238", // Warm ivory
    tipRgb: "255, 250, 244",
  },
  {
    anchor: { x: 11.7, y: 9.7 },
    spring: 0.064,
    friction: 0.84,
    coreRgb: "235, 222, 204", // Champagne
    tipRgb: "248, 240, 228",
  },
  {
    anchor: { x: 9.7, y: 11.7 },
    spring: 0.054,
    friction: 0.86,
    coreRgb: "255, 178, 122", // Soft champagne-amber
    tipRgb: "255, 208, 170",
  },
  {
    anchor: { x: 7.5, y: 13.8 },
    spring: 0.044,
    friction: 0.88,
    coreRgb: "222, 126, 68", // Muted amber
    tipRgb: "255, 162, 104",
  },
];

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function clamp(val: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, val));
}

function widthCallback(t: number): number {
  if (t < TAPER_EDGE) return lerp(0.1, 1, t / TAPER_EDGE);
  if (t > 1 - TAPER_EDGE) return lerp(0.1, 1, (1 - t) / TAPER_EDGE);
  return 1;
}

function createLines(originX = -240, originY = -240): FollowLine[] {
  return Array.from({ length: NUM_LINES }, (_, index) => {
    const spec = LINE_SPECS[index];
    const offset = { x: spec.anchor.x, y: spec.anchor.y };
    const points = Array.from({ length: NUM_POINTS }, () => ({
      x: originX + offset.x,
      y: originY + offset.y,
    }));

    return {
      points,
      offset,
      velocity: { x: 0, y: 0 },
      spring: spec.spring,
      friction: spec.friction,
      coreRgb: spec.coreRgb,
      tipRgb: spec.tipRgb,
    };
  });
}

function sampleSmoothCurve(points: Vec2[], subdivisions = 2): Vec2[] {
  if (points.length < 3) return points;
  const result: Vec2[] = [points[0]];

  for (let i = 1; i < points.length - 1; i++) {
    const pStart =
      i === 1
        ? points[0]
        : {
            x: (points[i - 1].x + points[i].x) * 0.5,
            y: (points[i - 1].y + points[i].y) * 0.5,
          };
    const ctrl = points[i];
    const pEnd =
      i === points.length - 2
        ? points[points.length - 1]
        : {
            x: (points[i].x + points[i + 1].x) * 0.5,
            y: (points[i].y + points[i + 1].y) * 0.5,
          };

    for (let s = 1; s <= subdivisions; s++) {
      const t = s / subdivisions;
      const omt = 1 - t;
      result.push({
        x: omt * omt * pStart.x + 2 * omt * t * ctrl.x + t * t * pEnd.x,
        y: omt * omt * pStart.y + 2 * omt * t * ctrl.y + t * t * pEnd.y,
      });
    }
  }

  return result;
}

function drawTaperedRibbon(
  ctx: CanvasRenderingContext2D,
  line: FollowLine,
  normalizedWidth: number,
  opacity: number
) {
  const curve = sampleSmoothCurve(line.points, 2);
  if (curve.length < 2) return;

  const head = curve[0];
  const tail = curve[curve.length - 1];
  const span = Math.hypot(tail.x - head.x, tail.y - head.y);

  if (span < 1.2 || opacity <= 0.01) return;

  const peakWidth = lerp(0.7, 3.8, normalizedWidth);
  const leftSide: Vec2[] = [];
  const rightSide: Vec2[] = [];
  let prevNormalX = 0;
  let prevNormalY = 1;

  for (let i = 0; i < curve.length; i++) {
    const prev = curve[Math.max(0, i - 1)];
    const next = curve[Math.min(curve.length - 1, i + 1)];
    let tx = next.x - prev.x;
    let ty = next.y - prev.y;
    const len = Math.hypot(tx, ty);

    let nx = prevNormalX;
    let ny = prevNormalY;
    if (len > 0.001) {
      tx /= len;
      ty /= len;
      nx = -ty;
      ny = tx;
      prevNormalX = nx;
      prevNormalY = ny;
    }

    const t = i / (curve.length - 1);
    const halfW = peakWidth * widthCallback(t) * 0.5;
    leftSide.push({ x: curve[i].x + nx * halfW, y: curve[i].y + ny * halfW });
    rightSide.push({ x: curve[i].x - nx * halfW, y: curve[i].y - ny * halfW });
  }

  const drawPolygonPass = (widthScale: number, alpha: number) => {
    const grad = ctx.createLinearGradient(head.x, head.y, tail.x, tail.y);
    grad.addColorStop(0, `rgba(${line.tipRgb}, ${(alpha * 0.92).toFixed(3)})`);
    grad.addColorStop(0.55, `rgba(${line.coreRgb}, ${(alpha * 0.72).toFixed(3)})`);
    grad.addColorStop(1, `rgba(${line.coreRgb}, ${(alpha * 0.08).toFixed(3)})`);

    ctx.fillStyle = grad;
    ctx.beginPath();

    for (let i = 0; i < curve.length; i++) {
      const lx = lerp(curve[i].x, leftSide[i].x, widthScale);
      const ly = lerp(curve[i].y, leftSide[i].y, widthScale);
      if (i === 0) ctx.moveTo(lx, ly);
      else ctx.lineTo(lx, ly);
    }

    for (let i = curve.length - 1; i >= 0; i--) {
      const rx = lerp(curve[i].x, rightSide[i].x, widthScale);
      const ry = lerp(curve[i].y, rightSide[i].y, widthScale);
      ctx.lineTo(rx, ry);
    }

    ctx.closePath();
    ctx.fill();
  };

  drawPolygonPass(2.2, opacity * 0.13);
  drawPolygonPass(1, opacity * 0.82);
}

function traceRoundedPolygon(
  ctx: CanvasRenderingContext2D,
  vertices: Vec2[],
  radii: number[]
) {
  const count = vertices.length;
  ctx.beginPath();

  for (let i = 0; i < count; i++) {
    const prev = vertices[(i - 1 + count) % count];
    const curr = vertices[i];
    const next = vertices[(i + 1) % count];

    const vPrevX = prev.x - curr.x;
    const vPrevY = prev.y - curr.y;
    const vNextX = next.x - curr.x;
    const vNextY = next.y - curr.y;

    const lenPrev = Math.hypot(vPrevX, vPrevY) || 1;
    const lenNext = Math.hypot(vNextX, vNextY) || 1;
    const radius = Math.min(radii[i], lenPrev * 0.45, lenNext * 0.45);

    const entryX = curr.x + (vPrevX / lenPrev) * radius;
    const entryY = curr.y + (vPrevY / lenPrev) * radius;
    const exitX = curr.x + (vNextX / lenNext) * radius;
    const exitY = curr.y + (vNextY / lenNext) * radius;

    if (i === 0) {
      ctx.moveTo(entryX, entryY);
    } else {
      ctx.lineTo(entryX, entryY);
    }
    ctx.quadraticCurveTo(curr.x, curr.y, exitX, exitY);
  }

  ctx.closePath();
}

function drawNavigateHead(
  ctx: CanvasRenderingContext2D,
  headPos: Vec2,
  scale: number,
  hoverBlend: number
) {
  ctx.save();
  ctx.translate(headPos.x, headPos.y);
  ctx.scale(scale, scale);

  // Subtle ambient halo behind the dart without harsh gaming glow
  ctx.save();
  ctx.shadowColor = `rgba(255, 178, 122, ${lerp(0.22, 0.42, hoverBlend).toFixed(3)})`;
  ctx.shadowBlur = lerp(10, 16, hoverBlend);
  traceRoundedPolygon(ctx, NAV_VERTICES, NAV_RADII);
  ctx.fillStyle = "rgba(11, 10, 13, 0.35)";
  ctx.fill();
  ctx.restore();

  traceRoundedPolygon(ctx, NAV_VERTICES, NAV_RADII);

  // Warm ivory -> subtle champagne gradient on hover
  const fillGrad = ctx.createLinearGradient(0, 0, 18, 18);
  const r0 = Math.round(lerp(245, 255, hoverBlend));
  const g0 = Math.round(lerp(242, 232, hoverBlend));
  const b0 = Math.round(lerp(236, 206, hoverBlend));
  const r1 = Math.round(lerp(230, 255, hoverBlend));
  const g1 = Math.round(lerp(217, 184, hoverBlend));
  const b1 = Math.round(lerp(198, 132, hoverBlend));

  fillGrad.addColorStop(0, `rgb(${r0}, ${g0}, ${b0})`);
  fillGrad.addColorStop(1, `rgb(${r1}, ${g1}, ${b1})`);
  ctx.fillStyle = fillGrad;
  ctx.fill();

  // Crisp 0.9px hairline contour so the head reads cleanly over both bright text and obsidian
  ctx.lineWidth = 0.9;
  ctx.strokeStyle = `rgba(11, 10, 13, ${lerp(0.5, 0.65, hoverBlend).toFixed(2)})`;
  ctx.stroke();

  ctx.restore();
}

export function CustomCursor() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const pointerQuery = window.matchMedia("(hover: hover) and (pointer: fine)");
    const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");

    if (!pointerQuery.matches || motionQuery.matches) {
      return;
    }

    let enabled = true;
    let active = false;
    let initialized = false;
    let rafId = 0;
    let width = 0;
    let height = 0;
    let lastTime = 0;

    const target: Vec2 = { x: -240, y: -240 };
    const headPos: Vec2 = { x: -240, y: -240 };
    const prevPointer: Vec2 = { x: -240, y: -240 };
    let moveAccumX = 0;
    let moveAccumY = 0;
    let mouseSpeed = 0;
    let lineWidthValue = 0.01;
    let trailOpacity = 0;
    let hoveringInteractive = false;
    let hoveringTextInput = false;
    let hoverBlend = 0;
    let pressed = false;
    let scale = 1;

    const lines = createLines();

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.max(1, Math.round(width * dpr));
      canvas.height = Math.max(1, Math.round(height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const snapCursor = (x: number, y: number) => {
      headPos.x = x;
      headPos.y = y;
      for (const line of lines) {
        line.velocity.x = 0;
        line.velocity.y = 0;
        for (const pt of line.points) {
          pt.x = x + line.offset.x;
          pt.y = y + line.offset.y;
        }
      }
    };

    const stopLoop = () => {
      if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = 0;
      }
      lastTime = 0;
    };

    const resetAndClear = () => {
      active = false;
      initialized = false;
      moveAccumX = 0;
      moveAccumY = 0;
      mouseSpeed = 0;
      lineWidthValue = 0.01;
      trailOpacity = 0;
      hoveringInteractive = false;
      hoveringTextInput = false;
      hoverBlend = 0;
      pressed = false;
      scale = 1;
      document.documentElement.classList.remove(CURSOR_CLASS);
      stopLoop();
      ctx.clearRect(0, 0, width, height);
    };

    const update = (now: number) => {
      rafId = 0;
      if (!enabled || !active || document.hidden) return;

      const dt = lastTime ? Math.max(1, now - lastTime) : 16.6667;
      lastTime = now;
      const dtFactor = clamp(dt / 16, 0.35, 2.2);

      // Smooth yet responsive head interpolation so pointer clicks feel accurate
      const headLerp = 1 - Math.pow(1 - 0.52, dtFactor);
      const headDx = target.x - headPos.x;
      const headDy = target.y - headPos.y;
      headPos.x += headDx * headLerp;
      headPos.y += headDy * headLerp;

      const targetHover = hoveringInteractive ? 1 : 0;
      const targetScale = pressed ? 0.9 : hoveringInteractive ? 1.14 : 1;
      hoverBlend = lerp(hoverBlend, targetHover, clamp(0.18 * dtFactor, 0, 1));
      scale = lerp(scale, targetScale, clamp(0.22 * dtFactor, 0, 1));

      let totalMotion = Math.abs(headDx) + Math.abs(headDy);
      const anchorScale = scale * lerp(1, 0.88, hoverBlend);

      // Update the 4 MeshLine-inspired spring trails originating behind the Navigate head
      for (const line of lines) {
        for (let i = NUM_POINTS - 1; i >= 0; i--) {
          if (i === 0) {
            const tx = headPos.x + line.offset.x * anchorScale;
            const ty = headPos.y + line.offset.y * anchorScale;
            const fx = (tx - line.points[0].x) * line.spring * dtFactor;
            const fy = (ty - line.points[0].y) * line.spring * dtFactor;
            const drag = Math.pow(line.friction, dtFactor);

            line.velocity.x = (line.velocity.x + fx) * drag;
            line.velocity.y = (line.velocity.y + fy) * drag;
            line.points[0].x += line.velocity.x * dtFactor;
            line.points[0].y += line.velocity.y * dtFactor;

            totalMotion +=
              Math.abs(line.velocity.x) +
              Math.abs(line.velocity.y) +
              Math.abs(tx - line.points[0].x) +
              Math.abs(ty - line.points[0].y);
          } else {
            const follow = 1 - Math.pow(1 - TAIL_LERP, dtFactor);
            const prev = line.points[i - 1];
            const curr = line.points[i];
            const dx = prev.x - curr.x;
            const dy = prev.y - curr.y;
            curr.x += dx * follow;
            curr.y += dy * follow;
            totalMotion += Math.abs(dx) + Math.abs(dy);
          }
        }
      }

      const rawSpeed =
        (Math.hypot(moveAccumX, moveAccumY) / (dt / 16 || 1)) * 0.012;
      moveAccumX = 0;
      moveAccumY = 0;

      const speedLerp = 1 - Math.pow(1 - 0.15, dtFactor);
      mouseSpeed = lerp(mouseSpeed, rawSpeed, speedLerp);
      lineWidthValue = lerp(
        lineWidthValue,
        clamp(mouseSpeed, 0.01, 1),
        speedLerp
      );

      // Trails shine while flowing and dissolve gently behind the resting Navigate icon
      const targetTrailOpacity =
        mouseSpeed > 0.015 || totalMotion > 2.2 ? 0.92 : 0;
      trailOpacity = lerp(
        trailOpacity,
        targetTrailOpacity,
        clamp((targetTrailOpacity > trailOpacity ? 0.25 : 0.08) * dtFactor, 0, 1)
      );

      ctx.clearRect(0, 0, width, height);

      for (let i = lines.length - 1; i >= 0; i--) {
        drawTaperedRibbon(ctx, lines[i], lineWidthValue, trailOpacity);
      }

      drawNavigateHead(ctx, headPos, scale, hoverBlend);

      const settled =
        totalMotion < 0.08 &&
        mouseSpeed < 0.004 &&
        Math.abs(lineWidthValue - 0.01) < 0.004 &&
        Math.abs(trailOpacity - targetTrailOpacity) < 0.01 &&
        Math.abs(hoverBlend - targetHover) < 0.01 &&
        Math.abs(scale - targetScale) < 0.005;

      if (!settled) {
        rafId = window.requestAnimationFrame(update);
      } else {
        headPos.x = target.x;
        headPos.y = target.y;
        lastTime = 0;
      }
    };

    const wakeLoop = () => {
      if (!rafId && enabled && active && !document.hidden) {
        lastTime = performance.now();
        rafId = window.requestAnimationFrame(update);
      }
    };

    const onPointerMove = (event: PointerEvent) => {
      if (!enabled) return;
      if (event.pointerType && event.pointerType !== "mouse") {
        resetAndClear();
        return;
      }

      const x = event.clientX;
      const y = event.clientY;
      const isTextControl =
        event.target instanceof Element &&
        Boolean(event.target.closest(TEXT_INPUT_SELECTOR));

      if (isTextControl) {
        if (!hoveringTextInput) {
          hoveringTextInput = true;
          hoveringInteractive = false;
          pressed = false;
          stopLoop();
          ctx.clearRect(0, 0, width, height);
        }
        target.x = x;
        target.y = y;
        prevPointer.x = x;
        prevPointer.y = y;
        return;
      }

      if (hoveringTextInput) {
        hoveringTextInput = false;
        if (initialized) {
          snapCursor(x, y);
        }
      }

      if (!initialized) {
        initialized = true;
        active = true;
        target.x = x;
        target.y = y;
        prevPointer.x = x;
        prevPointer.y = y;
        document.documentElement.classList.add(CURSOR_CLASS);
        snapCursor(x, y);
      } else {
        moveAccumX += x - prevPointer.x;
        moveAccumY += y - prevPointer.y;
        prevPointer.x = x;
        prevPointer.y = y;
        target.x = x;
        target.y = y;
        active = true;
      }

      hoveringInteractive =
        event.target instanceof Element &&
        Boolean(event.target.closest(INTERACTIVE_SELECTOR));

      wakeLoop();
    };

    const onPointerDown = (event: PointerEvent) => {
      if (event.pointerType && event.pointerType !== "mouse") {
        resetAndClear();
        return;
      }
      const isTextControl =
        event.target instanceof Element &&
        Boolean(event.target.closest(TEXT_INPUT_SELECTOR));
      if (!enabled || !active || hoveringTextInput || isTextControl) return;
      pressed = true;
      wakeLoop();
    };

    const onPointerUp = (event: PointerEvent) => {
      const isTextControl =
        event.target instanceof Element &&
        Boolean(event.target.closest(TEXT_INPUT_SELECTOR));
      pressed = false;
      if (!enabled || !active || hoveringTextInput || isTextControl) return;
      wakeLoop();
    };

    const onVisibilityChange = () => {
      if (document.hidden) {
        stopLoop();
      } else if (active && enabled) {
        wakeLoop();
      }
    };

    const onCapabilityChange = () => {
      enabled = pointerQuery.matches && !motionQuery.matches;
      if (!enabled) {
        resetAndClear();
      }
    };

    resize();
    window.addEventListener("resize", resize, { passive: true });
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("pointerdown", onPointerDown, { passive: true });
    window.addEventListener("pointerup", onPointerUp, { passive: true });
    window.addEventListener("blur", resetAndClear);
    document.addEventListener("mouseleave", resetAndClear);
    document.addEventListener("visibilitychange", onVisibilityChange);
    pointerQuery.addEventListener("change", onCapabilityChange);
    motionQuery.addEventListener("change", onCapabilityChange);

    return () => {
      stopLoop();
      document.documentElement.classList.remove(CURSOR_CLASS);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointerup", onPointerUp);
      window.removeEventListener("blur", resetAndClear);
      document.removeEventListener("mouseleave", resetAndClear);
      document.removeEventListener("visibilitychange", onVisibilityChange);
      pointerQuery.removeEventListener("change", onCapabilityChange);
      motionQuery.removeEventListener("change", onCapabilityChange);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="landing-cursor-canvas pointer-events-none fixed inset-0 z-[85] h-full w-full"
    />
  );
}
