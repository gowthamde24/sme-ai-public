import { cleanup, render } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it } from "vitest";

import { ReplyBox } from "./ReplyBox";

afterEach(cleanup);

/** The reply box (planner point 8, 28 Dec 2026): a long text could not be scrolled because the box carried `overflow-y-hidden`, which this app defines as `!important`: it beat the inline scroll setting. */
function Box({ value, scrollHeight }: { value: string; scrollHeight: number }) {
  const ref = React.useRef<HTMLTextAreaElement>(null);
  React.useLayoutEffect(() => {
    // jsdom has no layout: say how tall the text is
    if (ref.current) Object.defineProperty(ref.current, "scrollHeight", { configurable: true, get: () => scrollHeight });
  });
  return <ReplyBox id="r" value={value} onChange={() => {}} onSend={() => {}} placeholder="" maxLength={1000} inputRef={ref} />;
}

describe("the reply box", () => {
  it("never carries a class that forces its overflow (!important beats the scroll setting)", () => {
    const { container } = render(<Box value="x" scrollHeight={40} />);
    const cls = (container.querySelector("textarea") as HTMLTextAreaElement).className;
    expect(cls).not.toMatch(/overflow-y-hidden|overflow-hidden|overflow-clip/);
  });
  it("short text: no scrollbar; long text: grows to 40 % of the window and scrolls inside", () => {
    const { container, rerender } = render(<Box value="short" scrollHeight={48} />);
    const box = container.querySelector("textarea") as HTMLTextAreaElement;
    expect(box.style.overflowY).toBe("hidden");
    window.innerHeight = 800;
    Object.defineProperty(box, "scrollHeight", { configurable: true, get: () => 585 });
    rerender(<Box value={"long text ".repeat(100)} scrollHeight={585} />);
    expect(box.style.height).toBe("320px");
    expect(box.style.overflowY).toBe("scroll");
  });
});
