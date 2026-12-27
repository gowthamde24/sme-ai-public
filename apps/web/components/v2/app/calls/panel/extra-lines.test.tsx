import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh: nav.refresh }) }));

import { appDict } from "@/i18n/app";
import { mockOverview, type ExtraLine, type ExtraLines as Overview, type LineActions, type LineResult } from "@/lib/extra-lines/types";
import { MOCK_LINES } from "@/lib/phone-lines/types";
import { expectNoSentenceForm } from "@/test/helpers/no-sentence-form";

import { CallsAtOnce } from "./CallsAtOnce";
import { ADDING_EVERY_MS, ADDING_WATCH_MS } from "./ExtraLines";

const W = appDict("en") as Record<string, string>;
const CREDITS = "/app/tenants/11111111-1111-4111-8111-111111111111/billing";
const LINE = (over: Partial<ExtraLine> = {}): ExtraLine => ({ id: "00000000-0000-4000-8000-000000000001", status: "active", working: true, paidUntil: "2026-12-12T06:00:00Z", cancelAtEnd: false, graceUntil: null, ...over });
const overview = (over: Partial<Overview> = {}): Overview => ({ ...mockOverview(0, 0), ...over });
/** The one button for a line: the price is in it before anyone presses it (owner, 27 Dec 2026). */
const ADD = "Add a line, ₹199 a month";
const OK: LineResult = { ok: true };

afterEach(() => {
  cleanup();
  nav.refresh.mockReset();
});

function draw(o: Overview, actions: Partial<LineActions> = {}, owner = true) {
  const all: LineActions = { add: vi.fn(async () => OK), cancel: vi.fn(async () => OK), keep: vi.fn(async () => OK), ...actions };
  const view = render(<CallsAtOnce words={W} lines={MOCK_LINES} owner={owner} extra={{ overview: o, actions: all, creditsHref: CREDITS, locale: "en-IN", test: false }} />);
  return { ...view, actions: all };
}

describe("Add one more line (EXTRA_LINES on)", () => {
  it("is a button, not a mail to us; the price is plain text first, then one confirm; no card, no sentence with blanks", () => {
    const { container } = draw(overview());
    expect(screen.queryByRole("link", { name: "Add one more line" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: ADD }));
    const group = screen.getByRole("group", { name: "Add one more line" });
    expect(within(group).getByText("₹199 a month for each extra line.")).toBeInTheDocument();
    expect(within(group).getByText(/Taken from your credits each month\. GST was already added/)).toBeInTheDocument();
    expect(within(group).getByRole("button", { name: "Add the line" })).toBeInTheDocument();
    expect(group.className).not.toMatch(/rounded|shadow|bg-/);
    expectNoSentenceForm(container);
    fireEvent.click(within(group).getByRole("button", { name: "Not now" }));
    expect(screen.queryByRole("group", { name: "Add one more line" })).toBeNull();
  });
  it("confirming asks for the line once, says it is done and refreshes the page", async () => {
    const add = vi.fn(async (_key: string): Promise<LineResult> => OK);
    draw(overview(), { add });
    fireEvent.click(screen.getByRole("button", { name: ADD }));
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Done. The new line is listed below."));
    expect(add).toHaveBeenCalledTimes(1);
    expect(add.mock.calls[0]?.[0]).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
    expect(nav.refresh).toHaveBeenCalled();
  });
  it("a press that failed and is pressed again keeps its key: one line, one charge", async () => {
    const add = vi.fn<(key: string) => Promise<LineResult>>().mockResolvedValueOnce({ ok: false, error: "down" }).mockResolvedValueOnce(OK);
    draw(overview(), { add });
    fireEvent.click(screen.getByRole("button", { name: ADD }));
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    await screen.findByRole("alert");
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    await waitFor(() => expect(add).toHaveBeenCalledTimes(2));
    expect(add.mock.calls[1]?.[0]).toBe(add.mock.calls[0]?.[0]);
  });
  it("C1 review M3: 'unavailable' keeps the key until a 201, also across closing and reopening the card (a second line can never be bought by a retry)", async () => {
    const add = vi.fn<(key: string) => Promise<LineResult>>().mockResolvedValueOnce({ ok: false, error: "unavailable" }).mockResolvedValueOnce({ ok: false, error: "down" }).mockResolvedValue(OK);
    draw(overview(), { add });
    fireEvent.click(screen.getByRole("button", { name: ADD }));
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    await screen.findByRole("alert");
    expect(screen.getByRole("alert")).toHaveTextContent("Not possible right now. You were not charged.");
    expect(screen.queryByRole("status")).toBeNull(); // a 409 is never shown as a success
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    await waitFor(() => expect(add).toHaveBeenCalledTimes(2));
    fireEvent.click(screen.getByRole("button", { name: "Not now" }));
    fireEvent.click(screen.getByRole("button", { name: ADD }));
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    await waitFor(() => expect(add).toHaveBeenCalledTimes(3));
    expect(new Set(add.mock.calls.map((c) => c[0])).size).toBe(1); // the same press every time until a 201
  });
  it("a clear 'not enough credits' may start fresh: the next press is a new purchase", async () => {
    const add = vi.fn<(key: string) => Promise<LineResult>>().mockResolvedValueOnce({ ok: false, error: "unavailable", reason: "not_enough_credits" }).mockResolvedValue(OK);
    draw(overview(), { add });
    fireEvent.click(screen.getByRole("button", { name: ADD }));
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    await screen.findByRole("alert");
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    await waitFor(() => expect(add).toHaveBeenCalledTimes(2));
    expect(add.mock.calls[1]?.[0]).not.toBe(add.mock.calls[0]?.[0]);
  });
  it("a line that was charged and then got no channel: the card says the money came back, in place of 'Done'", () => {
    draw(overview({ lastNotAdded: true }));
    expect(screen.getByRole("status")).toHaveTextContent("That line could not be added and you got your money back. You can try again.");
    cleanup();
    draw(overview());
    expect(screen.queryByRole("status")).toBeNull();
  });
  it("not_added (that press's line failed and was refunded): its own sentence, and the next press is a NEW purchase", async () => {
    const add = vi.fn<(key: string) => Promise<LineResult>>().mockResolvedValueOnce({ ok: false, error: "unavailable", reason: "not_added" }).mockResolvedValue(OK);
    draw(overview(), { add });
    fireEvent.click(screen.getByRole("button", { name: ADD }));
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    await screen.findByRole("alert");
    expect(screen.getByRole("alert")).toHaveTextContent("That line could not be added and you got your money back. You can try again.");
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    await waitFor(() => expect(add).toHaveBeenCalledTimes(2));
    expect(add.mock.calls[1]?.[0]).not.toBe(add.mock.calls[0]?.[0]);
  });
  it("a line still being added says so, never as working", () => {
    const o = overview();
    draw({ ...o, extra: [{ ...o.extra[0] ?? { id: "00000000-0000-4000-8000-000000000001", status: "active", paidUntil: "2026-12-26T00:00:00Z", cancelAtEnd: false, graceUntil: null }, working: false }] } as never, {});
    expect(screen.getByText("Being added. This usually takes a minute or two.")).toBeInTheDocument();
  });
  it("without enough credits: one plain sentence and a link to add credits; nothing says how much is missing", async () => {
    draw(overview(), { add: vi.fn(async () => ({ ok: false, error: "unavailable", reason: "not_enough_credits" }) as LineResult) });
    fireEvent.click(screen.getByRole("button", { name: ADD }));
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("There are not enough credits for a line.");
    expect(within(alert).getByRole("link", { name: "Add credits" })).toHaveAttribute("href", CREDITS);
    expect(nav.refresh).not.toHaveBeenCalled();
  });
  it.each([
    [{ ok: false, error: "unavailable", reason: "at_limit" }, "You have the most lines a workspace can have."],
    [{ ok: false, error: "unavailable", reason: "server_full" }, "We can't add a line right now. Write to us and we'll make room for you."],
    [{ ok: false, error: "unavailable", reason: "lines_coming" }, "We're getting more lines ready. Please try again in about 15 minutes. You were not charged."],
    [{ ok: false, error: "unavailable", reason: "lines_later" }, "We're getting more lines ready. Please try again later. You were not charged."],
    [{ ok: false, error: "unavailable", reason: "no_number" }, "Get a phone number first."],
    [{ ok: false, error: "unavailable" }, "Not possible right now. You were not charged. Please try again later."],
    [{ ok: false, error: "forbidden" }, "Only the Owner can add or cancel a line."],
    [{ ok: false, error: "step_up" }, "Sign in again with your second code"],
  ])("a refusal (%#) is said in plain words", async (result, sentence) => {
    draw(overview(), { add: vi.fn(async () => result as LineResult) });
    fireEvent.click(screen.getByRole("button", { name: ADD }));
    fireEvent.click(screen.getByRole("button", { name: "Add the line" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(sentence);
  });
  it("is for the Owner only, and not offered when no more can be added", () => {
    draw(overview(), {}, false);
    expect(screen.queryByRole("button", { name: ADD })).toBeNull();
    cleanup();
    draw(overview({ canAdd: false, total: 10, cap: 10 }));
    expect(screen.queryByRole("button", { name: ADD })).toBeNull();
    expect(screen.getByText(/most lines a workspace can have/)).toBeInTheDocument();
  });
  it("without the switch nothing is offered: no mail, no price (owner, 23 Dec 2026)", () => {
    const { container } = render(<CallsAtOnce words={W} lines={MOCK_LINES} owner />);
    expect(container.querySelector('[data-part="add-line"]')).toBeNull();
    expect(container.textContent).not.toMatch(/₹/);
  });
});

describe("the lines already bought", () => {
  it("are open rows that say what happens next, with one quiet button each", () => {
    const o = overview({ extra: [LINE(), LINE({ id: "00000000-0000-4000-8000-000000000002", cancelAtEnd: true }), LINE({ id: "00000000-0000-4000-8000-000000000003", status: "grace", graceUntil: "2026-12-15T06:00:00Z" }), LINE({ id: "00000000-0000-4000-8000-000000000004", status: "paused", working: false }), LINE({ id: "00000000-0000-4000-8000-000000000005", working: false })] });
    const { container } = draw(o);
    const rows = container.querySelectorAll("[data-line-row]");
    expect(rows).toHaveLength(5);
    expect(rows[0]).toHaveTextContent("Extra line 1");
    expect(rows[0]).toHaveTextContent("Renews on 12 Dec");
    expect(within(rows[0] as HTMLElement).getByRole("button", { name: "Cancel this line" })).toBeInTheDocument();
    expect(rows[1]).toHaveTextContent("Ends on 12 Dec. It works until then.");
    expect(within(rows[1] as HTMLElement).getByRole("button", { name: "Keep this line" })).toBeInTheDocument();
    expect(rows[2]).toHaveTextContent("Not paid yet. Add credits before 15 Dec or it pauses.");
    expect(rows[3]).toHaveTextContent("Paused. When you add credits, the line starts again and ₹199 is taken from them.");
    expect(within(rows[3] as HTMLElement).getByRole("button", { name: "Cancel this line" })).toBeInTheDocument();
    expect(rows[4]).toHaveTextContent("Being added. This usually takes a minute or two.");
    expect(container.querySelector('[data-part="extra-list"]')?.className ?? "").not.toMatch(/rounded|shadow/);
  });
  it("a paused line can be cancelled, so the next credits don't start and pay it again (money review, 24 Dec 2026)", async () => {
    const { actions } = draw(overview({ extra: [LINE({ status: "paused", working: false })] }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel this line" }));
    await waitFor(() => expect(actions.cancel).toHaveBeenCalledWith("00000000-0000-4000-8000-000000000001"));
    expect(nav.refresh).toHaveBeenCalledTimes(1);
  });
  it("cancel and keep ask the server for that line and refresh the page", async () => {
    const o = overview({ extra: [LINE(), LINE({ id: "00000000-0000-4000-8000-000000000002", cancelAtEnd: true })] });
    const { actions } = draw(o);
    fireEvent.click(screen.getByRole("button", { name: "Cancel this line" }));
    await waitFor(() => expect(actions.cancel).toHaveBeenCalledWith("00000000-0000-4000-8000-000000000001"));
    fireEvent.click(screen.getByRole("button", { name: "Keep this line" }));
    await waitFor(() => expect(actions.keep).toHaveBeenCalledWith("00000000-0000-4000-8000-000000000002"));
    expect(nav.refresh).toHaveBeenCalledTimes(2);
  });
});

describe("the block at the top of Phone numbers (planner, 24 Dec 2026)", () => {
  it("the bought lines are closed while every one simply renews, and open by themselves when one needs a look", () => {
    const { container } = draw(overview({ extra: [LINE(), LINE({ id: "00000000-0000-4000-8000-000000000002" })] }));
    expect(container.querySelector("details")).toHaveProperty("open", false);
    expect(container.querySelector("summary")).toHaveTextContent("Extra lines (2)");
    for (const over of [{ working: false }, { cancelAtEnd: true }, { status: "grace" as const, graceUntil: "2026-12-15T06:00:00Z" }, { status: "paused" as const, working: false }]) {
      cleanup();
      expect(draw(overview({ extra: [LINE(over)] })).container.querySelector("details"), JSON.stringify(over)).toHaveProperty("open", true);
    }
  });
  it("with extra lines off: only how many calls come in at once, no button and no price", () => {
    const { container } = render(<CallsAtOnce words={W} lines={MOCK_LINES} owner extra={null} />);
    expect(container.querySelector('[data-part="once-count"]')).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: ADD })).toBeNull();
    expect(container.textContent).not.toContain("₹");
  });
  it("'Being added' is read again every 20 s by itself, and stops after 5 minutes; a working line is not polled", () => {
    vi.useFakeTimers();
    try {
      const { unmount } = draw(overview({ extra: [LINE({ working: false })] }));
      vi.advanceTimersByTime(ADDING_EVERY_MS * 3);
      expect(nav.refresh).toHaveBeenCalledTimes(3);
      vi.advanceTimersByTime(ADDING_WATCH_MS);
      const after = nav.refresh.mock.calls.length;
      vi.advanceTimersByTime(ADDING_EVERY_MS * 5);
      expect(nav.refresh.mock.calls.length).toBe(after);
      unmount();
      nav.refresh.mockReset();
      draw(overview({ extra: [LINE({ working: true })] }));
      vi.advanceTimersByTime(ADDING_EVERY_MS * 3);
      expect(nav.refresh).not.toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
    }
  });
});
