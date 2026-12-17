import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/dynamic", () => ({ default: () => () => null }));

import { appDict } from "@/i18n/app";

import DayOne, { type DayOneActions } from "./DayOne";
import { stepViews } from "./steps";

const dict = appDict("en") as Record<string, string>;
const WORDS = Object.fromEntries(Object.entries(dict).filter(([k]) => k.startsWith("tv6.") || k.startsWith("dst.")));
const BASE = "/app/tenants/22222222-2222-2222-2222-222222222222";
const actions = (): DayOneActions => ({ skip: vi.fn(async () => undefined), goLive: vi.fn(async () => ({ ok: true, missing: [] })), testNumber: null });
const view = (done: Parameters<typeof stepViews>[0], canGoLive = false) => (
  <DayOne open name="Gowtham" steps={stepViews(done, BASE)} canGoLive={canGoLive} missing={[]} actions={actions()} words={WORDS} language="English" helpHref="/help" testCallHref={`${BASE}/calls`} />
);
afterEach(cleanup);

describe("First day, the open layout (FIRST_DAY_OPEN)", () => {
  it("is one title, a Skip link, a thin progress line and seven hairline rows: no ring, no cards, no 'Continue setup' button", () => {
    const { container } = render(view({ shop: true }));
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent("Gowtham");
    expect(screen.getByRole("button", { name: "Skip for now" })).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "1");
    expect(screen.getByText("1 of 7 done")).toBeInTheDocument();
    expect(container.querySelector('[data-part="progress-ring"]')).toBeNull();
    expect(screen.queryByText(/Continue setup/)).toBeNull();
    expect(container.querySelectorAll('[data-part="steps"] > li')).toHaveLength(7);
    expect(container.innerHTML).not.toMatch(/rounded-\[2|shadow-|gradient|ds-do/);
  });
  it("only the NEXT step is drawn big, with the one orange Start button; the seven rows are folded under 'All 7 steps' (owner, 14 Dec 2026)", () => {
    const { container } = render(view({ shop: true }));
    const next = container.querySelector('[data-part="next-step"]') as HTMLElement;
    expect(next).toHaveAttribute("data-step", "catalogue");
    expect(within(next).getByText("Add what you sell")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Start →" })).toHaveLength(1);
    expect(within(next).getByRole("link", { name: "Start →" })).toBeInTheDocument();
    const fold = container.querySelector('details[data-part="all-steps"]') as HTMLDetailsElement;
    expect(fold.open).toBe(false);
    expect(within(fold).getByText("All 7 steps")).toBeInTheDocument();
    const rows = [...container.querySelectorAll('[data-part="steps"] > li')] as HTMLElement[];
    expect(rows[0]).toHaveAttribute("data-state", "done");
    expect(rows[1]).toHaveAttribute("data-state", "current");
    expect(within(rows[2]).getByText("2 min")).toBeInTheDocument();
  });
  it("with every step done there is no next step and the list is open", () => {
    const { container } = render(view({ shop: true, catalogue: true, speaks: true, rules: true, practise: true, phone: true, sources: true }, true));
    expect(container.querySelector('[data-part="next-step"]')).toBeNull();
    expect((container.querySelector('details[data-part="all-steps"]') as HTMLDetailsElement).open).toBe(true);
  });
  it("names the second step 'Add what you sell'", () => {
    render(view({ shop: true }));
    expect(screen.getAllByRole("link", { name: "Add what you sell" }).length).toBeGreaterThan(0);
  });
  it("shows 'Go live' only when the steps are done (not before, even if it could go live)", () => {
    const { container, rerender } = render(view({ shop: true }, true));
    expect(container.querySelector('[data-part="go-live"]')).toBeNull();
    rerender(view({ shop: true, catalogue: true, speaks: true, rules: true, practise: true, phone: true, sources: true }, true));
    expect(container.querySelector('[data-part="go-live"]')).not.toBeNull();
  });
  it("'Go live' does not wait for the optional steps (their defaults work; 'Practise' is never read as done): the four needed ones are enough, and it can still not go live without them (audit, 17 Dec 2026)", () => {
    const { container, rerender } = render(view({ shop: true, catalogue: true, phone: true, sources: true }, true));
    expect(container.querySelector('[data-part="go-live"]')).not.toBeNull();
    rerender(view({ shop: true, catalogue: true, phone: true, sources: true }, false));
    expect(container.querySelector('[data-part="go-live"]')).toBeNull();
    rerender(view({ shop: true, catalogue: true, speaks: true, rules: true, practise: true, phone: true }, true));
    expect(container.querySelector('[data-part="go-live"]')).toBeNull();
  });
});
