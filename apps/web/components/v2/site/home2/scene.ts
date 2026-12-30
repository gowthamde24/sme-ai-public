/**
 * The home page's one drawing loop (landing v2, job landing-v2 part C): every canvas scene registers here, and ONE requestAnimationFrame paints the scenes that are on screen (an IntersectionObserver per canvas pauses the others).
 * The device pixel ratio is capped at 1.5 and the loop paints at most 30 times a second (owner, 12 Dec 2026: smooth scrolling on a real phone); the theme and "reduce motion" are read once, not every frame. With "reduce motion" each scene draws one
 * still frame (and again when its size changes), and nothing loops. The orbs are the product's own AssistantOrb, which keeps its own loop.
 * Client only; no React. The theme is read from the v2 root (`data-theme`, or the system's preference when the page follows it) so a scene can use the dark tokens' colours.
 */
export type SceneDraw = (ctx: CanvasRenderingContext2D, w: number, h: number, t: number, look: Look) => void;
/** What a scene needs to know about the page: dark theme, still (reduced motion), the ratio it draws at. */
export type Look = { dark: boolean; calm: boolean; dpr: number };

type Scene = { el: HTMLCanvasElement; draw: SceneDraw; visible: boolean; ctx: CanvasRenderingContext2D; drawn?: boolean; dark: boolean };

/** The highest device pixel ratio a scene draws at: sharper is not visible in these soft lines and costs a phone dearly. */
export const MAX_DPR = 1.5;
/** The shortest time between two painted frames (30 a second). */
const FRAME_MS = 1000 / 30 - 2;

const scenes = new Set<Scene>();
let frame = 0;
let start = 0;
let io: IntersectionObserver | null = null;
let ro: ResizeObserver | null = null;
let lastPaint = 0;
let calmNow: boolean | null = null;

export const isCalm = (): boolean => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
/** `isCalm`, read once and kept up to date by the media query (the loop asks every frame). */
function calmKept(): boolean {
  if (calmNow === null) {
    calmNow = isCalm();
    window.matchMedia?.("(prefers-reduced-motion: reduce)").addEventListener?.("change", (e) => void (calmNow = e.matches));
  }
  return calmNow;
}
export function isDark(el: Element): boolean {
  const root = el.closest('[data-ui="v2"]');
  const theme = root?.getAttribute("data-theme");
  if (theme === "dark") return true;
  if (theme === "light") return false;
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: dark)").matches === true;
}
/** Seconds since the page's scenes started (the same clock for every scene and island). */
export const sceneTime = (): number => (start ? (performance.now() - start) / 1000 : 0);

/** `still`: the settled picture (the frame "reduce motion" shows), drawn once for a scene that is not near the window yet, so a picture of the page taken at load, a print or a fast scroll never meets an empty canvas. */
function paint(s: Scene, now: number, still = false): void {
  const dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
  const w = Math.round((s.el.clientWidth || 1) * dpr);
  const h = Math.round((s.el.clientHeight || 1) * dpr);
  if (s.el.width !== w || s.el.height !== h) {
    s.el.width = w;
    s.el.height = h;
  }
  const calm = still || calmKept();
  s.drawn = true;
  s.draw(s.ctx, w, h, calm ? 1.3 : (now - start) / 1000, { dark: s.dark, calm, dpr });
}

function loop(now: number): void {
  if (now - lastPaint >= FRAME_MS) {
    lastPaint = now;
    for (const s of scenes) if (s.visible) paint(s, now);
  }
  frame = 0;
  wake();
}

/** The loop runs only while a scene is on screen: a waiting loop still wakes the page for every frame, also while it scrolls. The observer wakes it again. */
function wake(): void {
  if (frame) return;
  for (const s of scenes)
    if (s.visible) {
      frame = requestAnimationFrame(loop);
      return;
    }
}

/** Registers a canvas: it is painted while on screen. Returns the function that removes it. */
export function addScene(el: HTMLCanvasElement, draw: SceneDraw): () => void {
  const ctx = el.getContext("2d");
  if (!ctx) return () => undefined;
  if (!start) start = performance.now();
  // a scene is drawn only once it is near the window (the observer says so; a browser without one draws at once): nothing below the first screen is set up or painted while the page loads
  const hasIo = typeof IntersectionObserver !== "undefined";
  const s: Scene = { el, draw, visible: !hasIo, ctx, dark: isDark(el) };
  scenes.add(s);
  const calm = calmKept();
  if (hasIo && !io)
    io = new IntersectionObserver(
      (es) => {
        for (const e of es)
          for (const sc of scenes)
            if (sc.el === e.target) {
              sc.visible = e.isIntersecting;
              if (sc.visible) paint(sc, performance.now()); // the first frame when it comes near (and the only one with "reduce motion")
            }
        if (!calmKept()) wake();
      },
      { rootMargin: "200px 0px" },
    );
  io?.observe(el);
  if (typeof ResizeObserver !== "undefined" && !ro)
    ro = new ResizeObserver((es) => {
      for (const e of es)
        for (const sc of scenes) if (sc.el === e.target && (sc.visible ? isCalm() : sc.drawn)) paint(sc, performance.now(), !sc.visible); // (a resized canvas is cleared: draw it again)
    });
  ro?.observe(el);
  if (s.visible) paint(s, performance.now());
  else if (hasIo) {
    // the settled picture as soon as the browser is idle after the page has loaded (one frame, off the critical path); the sweep itself starts when the scene comes near the window
    const idle = (fn: () => void) => (typeof requestIdleCallback === "function" ? requestIdleCallback(fn, { timeout: 2000 }) : window.setTimeout(fn, 400));
    idle(() => {
      if (scenes.has(s) && !s.visible && !s.drawn) paint(s, performance.now(), true);
    });
  }
  if (!calm) wake();
  return () => {
    scenes.delete(s);
    io?.unobserve(el);
    ro?.unobserve(el);
    if (!scenes.size && frame) {
      cancelAnimationFrame(frame);
      frame = 0;
    }
  };
}

/** The bars' opacities, in steps: the bars of one step are drawn as ONE path (a few strokes a frame instead of one stroke and one new colour string per bar). */
const STEPS = 8;
const TOP = 1.25; // the noise below reaches 1.25 at most
const STEP_INK = Array.from({ length: STEPS }, (_, k) => `rgba(194,65,12,${Math.min(1, 0.25 + 0.6 * ((k + 0.5) / STEPS) * TOP).toFixed(3)})`);
const stepOf = new Uint8Array(240);
const lenOf = new Float32Array(240);

/** A voice spectrum: bars standing out from a circle, taller while speaking (`amp`); `boot` 0..1 grows them in at the start; `grow` lengthens the resting bar on a big ring. */
export function spectrum(ctx: CanvasRenderingContext2D, cx: number, cy: number, r0: number, amp: number, t: number, n: number, boot: number, grow = 1): void {
  const TAU = 6.2832;
  const count = Math.min(n, 240);
  ctx.lineWidth = 2.2;
  ctx.lineCap = "round";
  for (let i = 0; i < count; i++) {
    const nz = 0.5 + 0.5 * Math.sin(i * 0.73 + t * 7.1) * Math.sin(i * 0.29 - t * 4.3) + 0.25 * Math.sin(i * 1.9 + t * 11);
    lenOf[i] = (2 * grow + amp * Math.max(0.08, nz)) * boot;
    stepOf[i] = Math.min(STEPS - 1, Math.floor((Math.max(0, nz) / TOP) * STEPS)); // opacity 0.25 + 0.6 * nz, in eight steps
  }
  for (let k = 0; k < STEPS; k++) {
    let any = false;
    for (let i = 0; i < count; i++) {
      if (stepOf[i] !== k) continue;
      if (!any) {
        ctx.beginPath();
        any = true;
      }
      const a = (i / count) * TAU - Math.PI / 2;
      const c = Math.cos(a);
      const sn = Math.sin(a);
      ctx.moveTo(cx + c * r0, cy + sn * r0);
      ctx.lineTo(cx + c * (r0 + lenOf[i]), cy + sn * (r0 + lenOf[i]));
    }
    if (any) {
      ctx.strokeStyle = STEP_INK[k];
      ctx.stroke();
    }
  }
}

/** A point on a cubic Bézier curve. */
export type Pt = [number, number];
export function bez(p0: Pt, p1: Pt, p2: Pt, p3: Pt, u: number): Pt {
  const v = 1 - u;
  return [v * v * v * p0[0] + 3 * v * v * u * p1[0] + 3 * v * u * u * p2[0] + u * u * u * p3[0], v * v * v * p0[1] + 3 * v * v * u * p1[1] + 3 * v * u * u * p2[1] + u * u * u * p3[1]];
}
/** The ink of a scene's lines in the page's theme (the v2 tokens' ink, light on dark). */
export const inkOf = (look: Look): string => (look.dark ? "244,242,238" : "30,30,36");

/** The page's own font for a canvas: next/font gives the family a generated name, so a canvas asks the v2 root for it (`--v2-font-sans`) instead of naming it (which would fall back to the system font). There is ONE face. */
export function fontOf(el: Element): string {
  const root = el.closest('[data-ui="v2"]') ?? document.documentElement;
  const v = getComputedStyle(root).getPropertyValue("--v2-font-sans").trim();
  return v || '"Plus Jakarta Sans", system-ui, sans-serif';
}
