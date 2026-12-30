import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AssistantOrb } from "./AssistantOrb";

// jsdom has no canvas: a context that counts what is drawn
const draws = vi.fn();
const gradient = { addColorStop: () => undefined };
const ctx = new Proxy({} as Record<string, unknown>, {
  get: (target, key: string) => (key in target ? target[key] : key === "createRadialGradient" || key === "createLinearGradient" ? () => gradient : key === "clearRect" ? draws : () => undefined),
  set: (target, key: string, value) => ((target[key] = value), true),
});
let raf: FrameRequestCallback[] = [];

beforeEach(() => {
  draws.mockClear();
  raf = [];
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.stubGlobal("requestAnimationFrame", (f: FrameRequestCallback) => (raf.push(f), raf.length));
  vi.stubGlobal("cancelAnimationFrame", () => undefined);
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: false, media: q, addEventListener: () => undefined, removeEventListener: () => undefined }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("the assistant's orb", () => {
  it("is one decorative canvas that says its state, and fills its parent (or has a wrapper of its own size)", () => {
    const a = render(<AssistantOrb state="thinking" />).container;
    const canvas = a.querySelector("canvas")!;
    expect(canvas.getAttribute("aria-hidden")).toBe("true");
    expect(canvas.getAttribute("data-assistant-orb")).toBe("thinking");
    expect(canvas.hasAttribute("style")).toBe(false);
    const b = render(<AssistantOrb size={60} />).container;
    expect((b.querySelector("canvas")!.parentElement as HTMLElement).style.width).toBe("60px");
  });
  it("draws a frame at once and keeps drawing while it plays", () => {
    render(<AssistantOrb state="speaking" />);
    expect(draws).toHaveBeenCalledTimes(1);
    raf.shift()!(performance.now() + 100);
    expect(draws).toHaveBeenCalledTimes(2);
  });
  it("stands still (one frame, no loop) when it is `still` or the visitor asked for less motion", () => {
    render(<AssistantOrb still />);
    expect(draws).toHaveBeenCalledTimes(1);
    expect(raf).toHaveLength(0);
    cleanup();
    draws.mockClear();
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: true, media: q, addEventListener: () => undefined, removeEventListener: () => undefined }));
    render(<AssistantOrb state="speaking" />);
    expect(draws).toHaveBeenCalledTimes(1);
    expect(raf).toHaveLength(0);
  });
  it("reads the loudness from an analyser while listening", () => {
    const getByteTimeDomainData = vi.fn((a: Uint8Array) => a.fill(200));
    render(<AssistantOrb state="listening" analyser={{ getByteTimeDomainData } as unknown as AnalyserNode} />);
    expect(getByteTimeDomainData).toHaveBeenCalled();
  });
  it("draws at most 30 times a second when it moves by itself, and every frame when it follows a real voice", () => {
    const at = performance.now() + 1000;
    render(<AssistantOrb state="speaking" />);
    for (const ms of [0, 8, 16, 24, 32]) raf.shift()!(at + ms);
    expect(draws).toHaveBeenCalledTimes(3); // the first picture, then at 0 and 32 ms
    cleanup();
    draws.mockClear();
    raf = [];
    render(<AssistantOrb state="speaking" analyser={{ getByteTimeDomainData: () => undefined } as unknown as AnalyserNode} />);
    for (const ms of [0, 8, 16, 24, 32]) raf.shift()!(at + ms);
    expect(draws).toHaveBeenCalledTimes(6);
  });
  it("has no loop while it is off screen", () => {
    let seen: (visible: boolean) => void = () => undefined;
    const cancel = vi.fn();
    vi.stubGlobal("cancelAnimationFrame", cancel);
    vi.stubGlobal("IntersectionObserver", class {
      constructor(cb: (es: { isIntersecting: boolean }[]) => void) {
        seen = (isIntersecting) => cb([{ isIntersecting }]);
      }
      observe() {}
      disconnect() {}
    });
    render(<AssistantOrb state="speaking" />);
    expect(raf).toHaveLength(1);
    seen(false);
    expect(cancel).toHaveBeenCalledWith(1);
    expect(raf).toHaveLength(1); // nothing new was asked for
    seen(true);
    expect(raf).toHaveLength(2);
  });
  it("does not fail where a canvas cannot be drawn", () => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    expect(() => render(<AssistantOrb />)).not.toThrow();
  });
});
