import { act, cleanup, fireEvent, render } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it } from "vitest";

import { useStickyScroll } from "./sticky-scroll";

/** A chat opened in a tab nobody looks at has no layout yet; it must still end at the newest line when the tab shows, and must not jump when the reader has scrolled (owner's report, 27 Dec 2026). */
function Box() {
  const { ref, onScroll } = useStickyScroll<HTMLOListElement>("3:last", "chat-1");
  return (
    <ol ref={ref} onScroll={onScroll} data-box="">
      <li>old</li>
      <li>newer</li>
      <li>newest</li>
    </ol>
  );
}
const box = () => document.querySelector("[data-box]") as HTMLOListElement;
const size = (el: HTMLElement, scrollHeight: number, clientHeight: number) => {
  Object.defineProperty(el, "scrollHeight", { configurable: true, value: scrollHeight });
  Object.defineProperty(el, "clientHeight", { configurable: true, value: clientHeight });
};
const show = (state: "visible" | "hidden") => {
  Object.defineProperty(document, "visibilityState", { configurable: true, value: state });
  document.dispatchEvent(new Event("visibilitychange"));
};
afterEach(() => {
  cleanup();
  show("visible");
});

describe("the newest message, also when the chat opened in a hidden tab", () => {
  it("a chat opened with no layout (height 0) goes to the end when the tab becomes visible, even if the browser fired a scroll event at the top meanwhile", () => {
    show("hidden");
    render(<Box />);
    const el = box();
    size(el, 0, 0); // a tab nobody looked at: nothing is laid out
    el.scrollTop = 0;
    fireEvent.scroll(el); // the late layout's own scroll event at the top: not the reader
    size(el, 900, 400);
    act(() => show("visible"));
    expect(el.scrollTop).toBe(900);
  });
  it("a reader who has scrolled up (wheel, touch, keys) is left alone when the tab shows again", () => {
    render(<Box />);
    const el = box();
    size(el, 900, 400);
    el.scrollTop = 900;
    fireEvent.wheel(el);
    el.scrollTop = 100;
    fireEvent.scroll(el); // the reader moved up
    size(el, 900, 400);
    act(() => show("visible"));
    expect(el.scrollTop).toBe(100);
  });
});
