import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/** The website's one drawing loop runs only while a drawing is on screen (30 Dec 2026: a waiting loop woke a phone for every frame while it scrolled). */
let raf: FrameRequestCallback[] = [];
let seen: (visible: boolean, el: Element) => void = () => undefined;

beforeEach(() => {
  vi.resetModules();
  raf = [];
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({} as unknown as CanvasRenderingContext2D);
  vi.stubGlobal("requestAnimationFrame", (f: FrameRequestCallback) => raf.push(f));
  vi.stubGlobal("cancelAnimationFrame", () => undefined);
  vi.stubGlobal("requestIdleCallback", () => 1);
  vi.stubGlobal("IntersectionObserver", class {
    constructor(cb: (es: { target: Element; isIntersecting: boolean }[]) => void) {
      seen = (isIntersecting, target) => cb([{ target, isIntersecting }]);
    }
    observe() {}
    unobserve() {}
  });
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
const motion = (reduce: boolean) => vi.stubGlobal("matchMedia", (q: string) => ({ matches: reduce && q.includes("reduced-motion"), addEventListener: () => undefined }));

describe("the drawing loop", () => {
  it("starts when a drawing comes on screen, stops when it leaves and starts again when it comes back", async () => {
    motion(false);
    const { addScene } = await import("./scene");
    const el = document.createElement("canvas");
    const draw = vi.fn();
    const remove = addScene(el, draw);
    expect(raf).toHaveLength(0);
    seen(true, el);
    expect(draw).toHaveBeenCalledTimes(1);
    expect(raf).toHaveLength(1);
    raf.shift()!(performance.now() + 100);
    expect(draw).toHaveBeenCalledTimes(2);
    expect(raf).toHaveLength(1);
    seen(false, el);
    raf.shift()!(performance.now() + 200);
    expect(draw).toHaveBeenCalledTimes(2);
    expect(raf).toHaveLength(0);
    seen(true, el);
    expect(raf).toHaveLength(1);
    remove();
  });
  it("draws one still picture and never loops with reduced motion", async () => {
    motion(true);
    const { addScene } = await import("./scene");
    const el = document.createElement("canvas");
    const draw = vi.fn();
    addScene(el, draw);
    seen(true, el);
    expect(draw).toHaveBeenCalledTimes(1);
    expect(raf).toHaveLength(0);
  });
});
