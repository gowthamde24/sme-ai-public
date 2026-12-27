import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: nav.push, refresh: vi.fn() }) }));
// the orb is a canvas: a plain stand-in here
vi.mock("@/components/v2/Orb", () => ({ Orb: () => <span data-orb /> }));

import { appDict } from "@/i18n/app";
import { MOCK_LINES, type Lines } from "@/lib/phone-lines/types";
import { expectNoSentenceForm } from "@/test/helpers/no-sentence-form";

import { cardBox } from "../../Card";
import { CallingRules } from "./CallingRules";
import { CallBillingFacts } from "./CallBillingFacts";
import { CallsAtOnce } from "./CallsAtOnce";
import { HearItYourself } from "./HearItYourself";

const dict = appDict("en") as Record<string, string>;
const W = dict;
const BASE = "/app/tenants/11111111-1111-4111-8111-111111111111";
afterEach(() => {
  cleanup();
  nav.push.mockReset();
});

describe("Before you start calling", () => {
  it("is open on the Calls page: OUR six rules as numbered open rows, then 'Learn more' to the acceptable-use page", () => {
    const { container } = render(<CallingRules words={W} open />);
    const details = container.querySelector("details") as HTMLDetailsElement;
    expect(details.open).toBe(true);
    const rows = within(container.querySelector("ol") as HTMLElement).getAllByRole("listitem");
    expect(rows).toHaveLength(6);
    expect(rows[0]).toHaveTextContent("Call only people with a recorded agreement to be phoned, who also wrote to you in the last 7 days (admission applications: 3 months) or have consent registered with a consent registrar. Buying or scraping lists is not allowed.");
    expect(rows[1]).toHaveTextContent("Calls are made only between 10:00 and 21:00.");
    expect(rows[2]).toHaveTextContent("If someone asks not to be called again, we add them to your do-not-call list automatically.");
    expect(rows[3]).toHaveTextContent("Your business is the caller on every call. You are responsible for what is said and who is called.");
    expect(rows[4]).toHaveTextContent("By default every call starts by saying it is an AI assistant calling for your business. It never claims to be a person, and says it is an AI when asked.");
    expect(rows[5]).toHaveTextContent("Registered telemarketing rules (DND/DLT) may apply to your business.");
    expect(screen.getByRole("heading", { name: "Before you start calling" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Learn more" })).toHaveAttribute("href", "/acceptable-use");
  });
  it("is folded on Lead sources: the summary offers 'Read the six rules', the rules are one tap away", () => {
    const { container } = render(<CallingRules words={W} open={false} />);
    expect((container.querySelector("details") as HTMLDetailsElement).open).toBe(false);
    expect(screen.getByText("Read the six rules")).toBeInTheDocument();
    fireEvent.click(container.querySelector("summary") as HTMLElement);
    // (jsdom toggles the attribute on a click of the summary)
    expect(container.querySelectorAll("li")).toHaveLength(6);
  });
  it("is one Card (the shared box, heading inside): no card per rule, no control, no sentence form, sharp corners", () => {
    const { container } = render(<CallingRules words={W} open />);
    expect(container.querySelector("input,select,textarea,button")).toBeNull();
    expect(container.querySelector("section")?.className).toBe(cardBox);
    expect(container.querySelector("section h2")).not.toBeNull();
    for (const li of container.querySelectorAll("li")) expect(li.className).not.toMatch(/rounded|shadow/);
    expect(container.innerHTML).not.toMatch(/rounded-(full|xl|2xl|lg)/);
    expectNoSentenceForm(container);
  });
});

describe("Hear it yourself", () => {
  it("is one card with one button; nobody is dialled and it costs nothing", () => {
    const { container } = render(<HearItYourself words={W} language="English" base={BASE} />);
    const card = container.querySelector('[data-part="hear-it-yourself"]') as HTMLElement;
    expect(within(card).getByRole("heading", { name: "Hear it yourself" })).toBeInTheDocument();
    expect(card).toHaveTextContent("Nobody is dialled and it costs nothing.");
    expect(within(card).getAllByRole("button")).toHaveLength(1);
    expect(within(card).getByRole("button", { name: "Start a test call" })).toBeInTheDocument();
    expectNoSentenceForm(container);
  });
  it("Start a test call opens the conversation in place (the browser-voice talk body, practice mode); Type goes to My assistant", () => {
    const { container } = render(<HearItYourself words={W} language="English" base={BASE} />);
    fireEvent.click(screen.getByRole("button", { name: "Start a test call" }));
    expect(container.querySelector('[data-part="talk-live"]')).not.toBeNull();
    expect(screen.queryByRole("button", { name: "Start a test call" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: dict["dst.type"] }));
    expect(nav.push).toHaveBeenCalledWith(`${BASE}/my-assistant`);
    expect(screen.getByRole("button", { name: "Start a test call" })).toBeInTheDocument();
  });
});

describe("Calls at once", () => {
  const draw = (lines: Lines | null, owner = true, test = false) => render(<CallsAtOnce words={W} lines={lines} owner={owner} test={test} />);
  const LINES = (total: number, inUse: number): Lines => ({ total, inUse, lines: Array.from({ length: total }, (_, i) => ({ n: i + 1, state: i < inUse ? ("on_call" as const) : ("open" as const) })) });
  const SHOWN = (c: HTMLElement) => c.querySelectorAll('[data-part="once-note"], [data-part="once-full"]');
  it("is ONE card with nothing folded away: one sentence, the count and one dot per line (owner, 27 Dec 2026: simpler)", () => {
    const { container } = draw(MOCK_LINES);
    expect(container.querySelector('[data-part="calls-at-once"]')?.className).toContain(cardBox);
    expect(container.querySelector("details")).toBeNull();
    expect(screen.getByRole("heading", { name: "Calls at the same time" })).toHaveAttribute("id", "cpn-once-h"); // (other pages link to it)
    expect(SHOWN(container)).toHaveLength(1);
    expect(container).toHaveTextContent("2 callers at a time, on all your numbers together. One more caller does not get through.");
    expect(container.querySelector('[data-part="once-count"]')).toHaveTextContent("1 of 2 talking now");
    expect([...container.querySelectorAll("[data-line]")].map((d) => d.getAttribute("data-state"))).toEqual(["on_call", "open"]);
    expect(container.querySelector('[data-part="once-dots"]')).toHaveAttribute("aria-hidden", "true"); // the count says it
  });
  it("one line: one caller at a time, never '1 callers'; busy: the sentence of now, and never both sentences", () => {
    const { container } = draw(LINES(1, 0));
    expect(container).toHaveTextContent("1 caller at a time. A second caller does not get through.");
    expect(container).not.toHaveTextContent("1 callers");
    cleanup();
    const busy = draw(LINES(1, 1)).container;
    expect(SHOWN(busy)).toHaveLength(1);
    expect(busy).toHaveTextContent("Your assistant is on a call now. If someone else calls, their call does not get through.");
    cleanup();
    const all = draw(LINES(3, 3)).container;
    expect(SHOWN(all)).toHaveLength(1);
    expect(all).toHaveTextContent("All lines are talking now. If one more person calls, their call does not get through.");
    expect(all).toHaveTextContent("3 of 3 talking now");
  });
  it("many lines are only counted, without a field of dots", () => {
    const { container } = draw(LINES(24, 2));
    expect(container.querySelector('[data-part="once-dots"]')).toBeNull();
    expect(container).toHaveTextContent("2 of 24 talking now");
  });
  it("with no line at all the Owner gets 'Buy a number'; a member does not", () => {
    render(<CallsAtOnce words={W} lines={LINES(0, 0)} owner buyHref="/b?buy=1" />);
    expect(screen.getByRole("link", { name: "Buy a number" })).toHaveAttribute("href", "/b?buy=1");
    cleanup();
    render(<CallsAtOnce words={W} lines={LINES(0, 0)} owner={false} buyHref="/b?buy=1" />);
    expect(screen.queryByRole("link", { name: "Buy a number" })).toBeNull();
  });
  it("the count is known and nothing is read (that part is off): the sentence alone, no count of now and nothing to buy", () => {
    const { container } = render(<CallsAtOnce words={W} lines={null} known={1} owner />);
    expect(container).toHaveTextContent("1 caller at a time. A second caller does not get through.");
    for (const p of ["once-count", "once-unread", "add-line"]) expect(container.querySelector(`[data-part="${p}"]`), p).toBeNull();
  });
  it("while extra lines are off there is no 'Add one more line', no mail and no price, for the Owner or anyone", () => {
    for (const owner of [true, false]) {
      const { container, unmount } = draw(MOCK_LINES, owner);
      expect(container.querySelector('[data-part="add-line"]')).toBeNull();
      expect(container.querySelector('a[href^="mailto:"]')).toBeNull();
      expect(container.textContent).not.toMatch(/₹/);
      unmount();
    }
  });
  it("a route that cannot be read says so and guesses nothing; no lines at all says calls are not on", () => {
    const { container } = draw(null);
    expect(container.querySelector('[data-part="once-unread"]')).toHaveTextContent("We could not read your lines just now.");
    expect(container.querySelector("[data-line]")).toBeNull();
    expect(screen.queryByText(/calls at once$/)).toBeNull();
    expect(screen.queryByRole("link", { name: "Add one more line (₹199 a month)" })).toBeNull();
    cleanup();
    const none = draw({ total: 0, inUse: 0, lines: [] });
    expect(none.container.querySelector('[data-part="once-none"]')).toHaveTextContent("Calls are not switched on for your business yet.");
    expect(screen.queryByRole("link", { name: "Add one more line (₹199 a month)" })).toBeNull();
  });
  it("the test data says so; there is no input anywhere (no sentence form)", () => {
    const { container } = draw(MOCK_LINES, true, true);
    expect(screen.getByText("Simulated: no line is read.")).toBeInTheDocument();
    expectNoSentenceForm(container);
  });
});

describe("How calls are billed", () => {
  it("four open rows with no Draft tag (call charging is wired): nothing for an unanswered call, 30-second blocks, calls you receive cost the same, testing is free", () => {
    const { container } = render(<CallBillingFacts words={W} />);
    expect(screen.getByRole("heading", { name: "How calls are billed" })).toBeInTheDocument();
    const rows = container.querySelectorAll("[data-row]");
    expect(rows).toHaveLength(4);
    expect(rows[0]).toHaveTextContent("Nobody picks up, or the line is busy");
    expect(rows[0]).toHaveTextContent("A call nobody answers costs nothing.");
    expect(rows[1]).toHaveTextContent("Calls are billed per 30 seconds, rounded up.");
    expect(rows[2]).toHaveTextContent("Calls you receive cost the same as calls we make for you.");
    expect(rows[3]).toHaveTextContent("Test calls and practice are free.");
    expect(container.querySelectorAll('[data-part="draft-tag"]')).toHaveLength(0);
  });
  it("writes no amount: the rates are the plan's, drawn by the page", () => {
    const { container } = render(<CallBillingFacts words={W} />);
    expect(container.textContent).not.toMatch(/₹|Rs\.? ?\d/);
    expectNoSentenceForm(container);
  });
});
