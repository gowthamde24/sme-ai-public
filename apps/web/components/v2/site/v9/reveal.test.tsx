import { act, cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Reveal } from "./below";

let seen: { options: IntersectionObserverInit | undefined; fire: (entries: { target: Element; isIntersecting: boolean; top: number }[]) => void };
class FakeObserver {
  constructor(callback: (e: unknown[]) => void, options?: IntersectionObserverInit) {
    seen = { options, fire: (entries) => callback(entries.map((e) => ({ target: e.target, isIntersecting: e.isIntersecting, boundingClientRect: { top: e.top } }))) };
  }
  observe() {}
  unobserve() {}
  disconnect() {}
}
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); document.body.innerHTML = ""; });

describe("sections below the first screen (site check, 11 Dec 2026: a fast swipe met blank space)", () => {
  const page = () => {
    document.body.innerHTML = '<div class="v9"><section data-reveal id="a"></section><section data-reveal id="b"></section><section data-reveal id="c"></section><section data-reveal id="d"></section></div>';
    vi.stubGlobal("IntersectionObserver", FakeObserver);
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue({ top: 5000 } as DOMRect);
    render(<Reveal />);
    return (id: string) => document.getElementById(id) as HTMLElement;
  };
  it("are shown a third of a screen before they are reached", () => {
    const el = page();
    expect(seen.options).toMatchObject({ threshold: 0, rootMargin: "0px 0px 35% 0px" });
    expect(el("a")).toHaveClass("rv-wait");
    act(() => seen.fire([{ target: el("a"), isIntersecting: true, top: 900 }, { target: el("b"), isIntersecting: false, top: 1800 }]));
    expect(el("a")).toHaveClass("is-shown");
    expect(el("b")).toHaveClass("rv-wait");
  });
  it("and the ones jumped over are shown with the one jumped to, or once passed", () => {
    const el = page();
    act(() => seen.fire([{ target: el("c"), isIntersecting: true, top: 80 }]));
    for (const id of ["a", "b", "c"]) expect(el(id), id).toHaveClass("is-shown");
    expect(el("d")).toHaveClass("rv-wait");
    act(() => seen.fire([{ target: el("d"), isIntersecting: false, top: -400 }]));
    expect(el("d")).toHaveClass("is-shown");
  });
});
