"use client";

import { useEffect, useRef } from "react";

/** What the orb is doing: calm ribbons (`idle`), ribbons that follow the microphone (`listening`), faster and tighter ones (`thinking`), ribbons that follow the voice (`speaking`). */
export type OrbMotion = "idle" | "listening" | "thinking" | "speaking";

type Wave = { c: string; a: number; k: number; s: number; p: number; h: number; o: number; l: number };
// the five ribbons: colour, size, wave count, speed, phase, thickness, height in the sphere, opacity (the brand's warm core, orange, peach, rose and cream)
const WAVES: Wave[] = [
  { c: "255,122,61", a: 0.34, k: 0.9, s: 0.55, p: 0, h: 0.3, o: -0.05, l: 0.85 },
  { c: "255,176,120", a: 0.3, k: 1.3, s: -0.42, p: 1.7, h: 0.22, o: 0.06, l: 0.75 },
  { c: "236,72,110", a: 0.28, k: 1.1, s: 0.35, p: 3.1, h: 0.2, o: 0.02, l: 0.55 },
  { c: "255,226,205", a: 0.22, k: 1.7, s: -0.65, p: 4.4, h: 0.09, o: -0.02, l: 0.8 },
  { c: "255,150,80", a: 0.4, k: 0.7, s: 0.28, p: 5.2, h: 0.16, o: 0, l: 0.45 },
];
const S = Math.sin;

/** Level of a Web Audio analyser, 0 to 1 (the loudness of what the microphone hears or what is being played). */
function level(a: AnalyserNode | null, buf: Uint8Array<ArrayBuffer>): number {
  if (!a) return -1;
  a.getByteTimeDomainData(buf);
  let sum = 0;
  for (const v of buf) sum += ((v - 128) / 128) ** 2;
  return Math.min(1, Math.sqrt(sum / buf.length) * 3.2);
}

/** What one canvas size needs every frame, made once (owner, 12 Dec 2026: no gradient, colour string or array is made per frame). */
type Kept = { W: number; step: number; n: number; bg: CanvasGradient; core: CanvasGradient; coreSpeak: CanvasGradient; shine: CanvasGradient; rim: CanvasGradient; fill: CanvasGradient[]; glow: CanvasGradient[]; top: Float32Array; bot: Float32Array };
const kept = new WeakMap<CanvasRenderingContext2D, Kept>();

function band(ctx: CanvasRenderingContext2D, W: number, c: string, l: number): CanvasGradient {
  const lg = ctx.createLinearGradient(0, 0, W, 0);
  lg.addColorStop(0, `rgba(${c},0)`);
  lg.addColorStop(0.25, `rgba(${c},${l * 0.7})`);
  lg.addColorStop(0.5, `rgba(${c},${l})`);
  lg.addColorStop(0.75, `rgba(${c},${l * 0.7})`);
  lg.addColorStop(1, `rgba(${c},0)`);
  return lg;
}

function keptFor(ctx: CanvasRenderingContext2D, W: number): Kept {
  const had = kept.get(ctx);
  if (had && had.W === W) return had;
  const r = W / 2;
  const radial = (x0: number, y0: number, r0: number, x1: number, y1: number, r1: number, stops: [number, string][]) => {
    const g = ctx.createRadialGradient(x0, y0, r0, x1, y1, r1);
    for (const [at, c] of stops) g.addColorStop(at, c);
    return g;
  };
  const step = Math.max(1, W / 120);
  const n = Math.floor((W + 2 * step) / step + 1e-9) + 1;
  const k: Kept = {
    W,
    step,
    n,
    bg: radial(r * 0.8, r * 0.7, r * 0.05, r, r, r * 1.02, [[0, "#2b2a31"], [0.55, "#1a1920"], [1, "#0e0d11"]]),
    core: radial(r, r * 1.02, 0, r, r, r * 0.75, [[0, "rgba(255,110,50,0.22)"], [1, "rgba(255,110,50,0)"]]),
    coreSpeak: radial(r, r * 1.02, 0, r, r, r * 0.75, [[0, "rgba(255,110,50,0.32)"], [1, "rgba(255,110,50,0)"]]),
    shine: radial(r * 0.62, r * 0.38, 0, r * 0.62, r * 0.38, r * 0.85, [[0, "rgba(255,255,255,.28)"], [0.3, "rgba(255,255,255,.07)"], [1, "rgba(255,255,255,0)"]]),
    rim: radial(r, r, r * 0.8, r, r, r, [[0, "rgba(255,140,90,0)"], [1, "rgba(255,150,100,.38)"]]),
    fill: WAVES.map((v) => band(ctx, W, v.c, v.l)),
    // the soft light around each ribbon: two wide strokes of the ribbon's own colour, faint (a blur shadow did this, and cost a phone a frame in four)
    glow: WAVES.map((v) => band(ctx, W, v.c, v.l * 0.16)),
    top: new Float32Array(n * 2),
    bot: new Float32Array(n * 2),
  };
  kept.set(ctx, k);
  return k;
}

function draw(ctx: CanvasRenderingContext2D, W: number, t: number, state: OrbMotion, lv: number): void {
  const r = W / 2;
  const speak = state === "speaking";
  const k = keptFor(ctx, W);
  // how much the ribbons rise (e), how fast they flow (sp) and how many waves fit (kk): calm, listening (the microphone), thinking (faster, tighter), speaking (the voice, or a pulse of its own)
  const e = state === "listening" ? 0.45 + 1.1 * (lv < 0 ? 0.25 + 0.2 * S(t * 3.1) : lv) : speak ? (lv < 0 ? 0.85 + 0.3 * S(t * 2.6) + 0.15 * S(t * 6.1) : 0.4 + 1.3 * lv) : state === "thinking" ? 0.5 : 0.45;
  const sp = state === "thinking" ? 2.1 : state === "idle" ? 0.7 : 1;
  const kk = state === "thinking" ? 1.5 : 1;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, W, W);
  ctx.save();
  ctx.beginPath();
  ctx.arc(r, r, r, 0, 6.2832);
  ctx.clip();
  ctx.fillStyle = k.bg;
  ctx.fillRect(0, 0, W, W);
  ctx.fillStyle = speak ? k.coreSpeak : k.core;
  ctx.fillRect(0, 0, W, W);
  ctx.globalCompositeOperation = "screen";
  ctx.lineJoin = "round";
  const { top, bot, step, n } = k;
  for (let w = 0; w < WAVES.length; w++) {
    const v = WAVES[w];
    for (let j = 0; j < n; j++) {
      const x = -step + j * step;
      const u = x / W;
      const env = Math.max(0, S(Math.PI * u)) ** 0.8;
      const y = r + v.o * r + S(t * sp * 0.4 + v.p) * r * 0.06 + (S(u * 6.2832 * v.k * kk + t * v.s * sp * 2.2 + v.p) * 0.75 + S(u * 9.74 - t * v.s * sp * 1.4 + v.p * 0.5) * 0.25) * v.a * r * e * env;
      const th = 1.3 * v.h * r * env * (0.55 + 0.45 * S(u * 5.34 + t * v.s * sp * 1.8 + v.p)) * (speak ? 1 : 0.8);
      top[j * 2] = x;
      top[j * 2 + 1] = y - th / 2;
      bot[j * 2] = x;
      bot[j * 2 + 1] = y + th / 2;
    }
    ctx.beginPath();
    ctx.moveTo(top[0], top[1]);
    for (let j = 1; j < n; j++) ctx.lineTo(top[j * 2], top[j * 2 + 1]);
    for (let j = n - 1; j >= 0; j--) ctx.lineTo(bot[j * 2], bot[j * 2 + 1]);
    ctx.closePath();
    ctx.strokeStyle = k.glow[w];
    ctx.lineWidth = r * 0.07;
    ctx.stroke();
    ctx.fillStyle = k.fill[w];
    ctx.fill();
  }
  ctx.globalCompositeOperation = "source-over";
  ctx.fillStyle = k.shine;
  ctx.fillRect(0, 0, W, W);
  ctx.fillStyle = k.rim;
  ctx.fillRect(0, 0, W, W);
  ctx.restore();
}

/**
 * the assistant, the assistant's picture: a glass sphere with ribbons of warm light flowing inside, drawn on a canvas (the one orb of the product: the Today card, the floating orb, voice mode, the live call, the setup, the home page).
 * `analyser` is a Web Audio analyser: while `listening` the ribbons follow the microphone, while `speaking` they follow the voice that is playing; without one, speaking pulses by itself and listening breathes. The drawing pauses while the orb is
 * off screen (IntersectionObserver), is capped at a device pixel ratio of 1.5, paints 30 times a second unless it follows a real voice (smooth scrolling on a phone), and with "reduce motion" (or `still`) is one frame and never moves. It fills its parent (`size` puts a width and height of its own on a wrapper), so nothing jumps
 * when it arrives. Decorative: the name beside it says what it is.
 */
/** The words the screens use for the circle (components/v2/Orb.tsx) and the motion each one means; mapped HERE, in the lazy chunk, so the screens carry no table of it. */
const MOTION_OF: Record<string, OrbMotion> = { still: "idle", ambient: "idle", listen: "listening", think: "thinking", speak: "speaking" };

export function AssistantOrb({ state: given = "idle", size, still = false, analyser = null }: { state?: OrbMotion | "still" | "ambient" | "listen" | "think" | "speak"; size?: number; still?: boolean; analyser?: AnalyserNode | null }) {
  const state = MOTION_OF[given] ?? (given as OrbMotion);
  const canvas = useRef<HTMLCanvasElement>(null);
  const live = useRef({ state, analyser });
  useEffect(() => {
    live.current = { state, analyser }; // read by the drawing loop, which must not restart when the state changes
  });
  useEffect(() => {
    const el = canvas.current;
    const ctx = el?.getContext("2d");
    if (!el || !ctx) return;
    const calm = still || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const buf = new Uint8Array(new ArrayBuffer(256));
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    let frame = 0;
    let last = 0;
    const start = performance.now();
    const paint = (now: number) => {
      const w = Math.round((el.clientWidth || size || 40) * dpr);
      // both sides: at a device pixel ratio of 1 a 300 px orb wants 300, which is also a canvas's default WIDTH, so a width-only check left the default height of 150 (a stretched egg)
      if (el.width !== w || el.height !== w) el.width = el.height = w;
      const { state: s, analyser: a } = live.current;
      draw(ctx, w, calm ? 1.3 : (now - start) / 1000, s, level(a, buf));
    };
    const loop = (now: number) => {
      // 30 frames a second is enough for ribbons that move by themselves; only a real voice (an analyser) is followed at the screen's own rate (30 Dec 2026: the website's first screen drew its orb 60 to 120 times a second)
      if ((live.current.analyser && live.current.state !== "idle") || now - last >= 1000 / 30 - 2) {
        last = now;
        paint(now);
      }
      frame = requestAnimationFrame(loop);
    };
    paint(start);
    const io = typeof IntersectionObserver === "undefined" || calm ? null : new IntersectionObserver((es) => {
      // off screen there is no loop at all: a waiting loop still wakes the page for every frame, also while it scrolls
      cancelAnimationFrame(frame);
      if (es[es.length - 1].isIntersecting) frame = requestAnimationFrame(loop);
    });
    io?.observe(el);
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(() => paint(performance.now()));
    ro?.observe(el);
    if (!calm) frame = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(frame);
      io?.disconnect();
      ro?.disconnect();
    };
  }, [still, size]);
  const orb = <canvas ref={canvas} aria-hidden="true" data-assistant-orb={state} className="block size-full rounded-full" />;
  return size ? (
    <span style={{ display: "block", width: size, height: size, flex: "none" }}>{orb}</span>
  ) : (
    orb
  );
}
