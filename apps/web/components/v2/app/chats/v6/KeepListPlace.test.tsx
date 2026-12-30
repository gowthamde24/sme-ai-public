import { cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { KeepListPlace } from "./KeepListPlace";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const list = () => (
  <KeepListPlace className="x">
    <li><a href="/c/1">One</a></li>
    <li><a href="/c/2">Two</a></li>
  </KeepListPlace>
);

describe("KeepListPlace: a list drawn again after a press on a row takes its place and its focus back", () => {
  it("restores the scroll and focuses the pressed row", () => {
    const a = render(list());
    const ul = a.container.querySelector("ul")!;
    ul.scrollTop = 321;
    fireEvent.click(a.getByText("Two"));
    a.unmount();
    const b = render(list());
    expect(b.container.querySelector("ul")!.scrollTop).toBe(321);
    expect(document.activeElement).toBe(b.getByText("Two"));
  });
  it("a list drawn without a press, or long after one, starts at the top without taking the focus", () => {
    vi.useFakeTimers();
    const a = render(list());
    a.container.querySelector("ul")!.scrollTop = 99;
    fireEvent.click(a.getByText("One"));
    a.unmount();
    vi.advanceTimersByTime(6000);
    const b = render(list());
    expect(b.container.querySelector("ul")!.scrollTop).toBe(0);
    expect(document.activeElement).toBe(document.body);
    b.unmount();
    expect(render(list()).container.querySelector("ul")!.scrollTop).toBe(0);
  });
  it("a press with a modifier key (a new tab) keeps nothing", () => {
    const a = render(list());
    a.container.querySelector("ul")!.scrollTop = 50;
    fireEvent.click(a.getByText("One"), { ctrlKey: true });
    a.unmount();
    expect(render(list()).container.querySelector("ul")!.scrollTop).toBe(0);
  });
});
