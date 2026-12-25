import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it } from "vitest";

import { COLOUR_DOT, MultiPick } from "./MultiPick";

/** One compact field for the colours and the occasions of a saree (owner, 25 Dec 2026: the 17 tick boxes looked bad). */
afterEach(cleanup);
const words = { choose: "Choose", done: "Done", remove: (n: string) => `Remove ${n}`, none: "None chosen yet", count: (n: number, m: number) => `${n} of ${m} chosen` };
const COLOURS = ["red", "maroon", "pink", "orange", "yellow"] as const;
function Harness({ start = [] as string[] }) {
  const [v, setV] = React.useState<string[]>(start);
  return <MultiPick id="c" label="Colours" options={COLOURS} value={v} max={4} text={(c) => c[0].toUpperCase() + c.slice(1)} dot={(c) => COLOUR_DOT[c] ?? null} onChange={setV} words={words} />;
}

describe("MultiPick", () => {
  it("closed: the picked ones as removable tags and one Choose button; open: plain checkboxes with a dot", () => {
    render(<Harness start={["red"]} />);
    expect(document.querySelector('[data-tag="red"]')).toHaveTextContent("Red");
    expect(screen.queryByRole("checkbox")).toBeNull();
    const open = screen.getByRole("button", { name: "Colours Choose" });
    expect(open).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(open);
    expect(open).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByLabelText("Red")).toBeChecked();
    expect(screen.getByText("1 of 4 chosen")).toBeInTheDocument();
  });
  it("one to four: the fifth is off; a tag's x removes it; Escape closes and gives the focus back", () => {
    render(<Harness />);
    fireEvent.click(screen.getByRole("button", { name: "Colours Choose" }));
    for (const c of ["Red", "Maroon", "Pink", "Orange"]) fireEvent.click(screen.getByLabelText(c));
    expect(screen.getByLabelText("Yellow")).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Remove Pink" }));
    expect(screen.getByLabelText("Yellow")).toBeEnabled();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Colours Choose" }));
    expect(within(document.querySelector('[data-part="pick-c"]') as HTMLElement).getAllByRole("button", { name: /Remove/ })).toHaveLength(3);
  });
});
