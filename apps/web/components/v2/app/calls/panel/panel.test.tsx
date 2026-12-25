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
  it("is ONE Card, open from the start (planner, 24 Dec 2026: the owner could not find it): '1 of 2 in use' in the summary; the heading is inside the summary; a person can still fold it", () => {
    const { container } = draw(MOCK_LINES);
    const details = container.querySelector('[data-part="calls-at-once"] details') as HTMLDetailsElement;
    expect(details.open).toBe(true);
    expect(within(details).getByText("Your assistant can talk to 2 callers at the same time, on all your numbers together.")).toBeInTheDocument();
    fireEvent.click(details.querySelector("summary") as HTMLElement);
    expect(details.open).toBe(false);
    expect(container.querySelector('[data-part="calls-at-once"]')?.className).toContain(cardBox);
    expect(details.querySelector("summary h2")).toHaveTextContent("How many calls at the same time");
    expect(details.querySelector("summary")).toHaveTextContent("1 talking now, up to 2");
    fireEvent.click(details.querySelector("summary") as HTMLElement);
    expect(details.open).toBe(true);
    expect(within(details).getByText("Your assistant can talk to 2 callers at the same time, on all your numbers together.")).toBeInTheDocument();
  });
  it("opens by itself when every line is in use: says so plainly and offers nothing while extra lines are off (owner, 23 Dec: nothing offered before it is proven)", () => {
    const { container } = draw({ total: 2, inUse: 2, lines: [1, 2].map((n) => ({ n, state: "on_call" as const })) });
    const details = container.querySelector("details") as HTMLDetailsElement;
    expect(details.open).toBe(true);
    expect(container.querySelector('[data-part="once-full"]')).toHaveTextContent("All lines are talking now. If one more person calls, their call does not get through.");
    expect(container.querySelector('[data-part="once-note"]')).toBeNull();
    expect(container.querySelector('[data-part="add-line"]')).toBeNull();
    expect(container.textContent).not.toMatch(/₹|a month/);
  });
  it("one line (the shop's one included line): the sentences say one call at a time, never 'all are talking', and promise no line", () => {
    const { container, unmount } = draw({ total: 1, inUse: 0, lines: [{ n: 1, state: "open" as const }] });
    expect(container.textContent).toContain("Your assistant can talk to one caller at a time, on all your numbers together.");
    expect(container.textContent).not.toContain("1 callers");
    expect(container.querySelector('[data-part="once-note"]')).toHaveTextContent("Your assistant takes one call at a time. If someone calls while it is on a call, their call does not get through.");
    unmount();
    const busy = draw({ total: 1, inUse: 1, lines: [{ n: 1, state: "on_call" as const }] });
    expect(busy.container.querySelector('[data-part="once-full"]')).toHaveTextContent("Your assistant is on a call now. If someone else calls, their call does not get through.");
    expect(busy.container.textContent).not.toMatch(/Add one more line|₹/);
  });
  it("with no line at all the Owner gets 'Buy a number'; a member does not", () => {
    const none: Lines = { total: 0, inUse: 0, lines: [] };
    const a = render(<CallsAtOnce words={W} lines={none} owner buyHref="/b?buy=1" />);
    expect(a.container.querySelector("details")).toHaveProperty("open", true); // open: "no number yet" is said at once
    expect(screen.getByRole("link", { name: "Buy a number" })).toHaveAttribute("href", "/b?buy=1");
    cleanup();
    render(<CallsAtOnce words={W} lines={none} owner={false} buyHref="/b?buy=1" />);
    expect(screen.queryByRole("link", { name: "Buy a number" })).toBeNull();
  });
  it("says '1 of 2 in use', that the lines are shared, and draws one box per line: Open (dashed) or In use (solid edge); sharp corners", () => {
    const { container } = draw(MOCK_LINES);
    expect(screen.getByRole("heading", { name: "How many calls at the same time" })).toBeInTheDocument();
    expect(screen.getByText("1 talking now, up to 2")).toBeInTheDocument();
    expect(screen.getByText("Your assistant can talk to 2 callers at the same time, on all your numbers together.")).toBeInTheDocument();
    const tiles = container.querySelectorAll("[data-line]");
    expect(tiles).toHaveLength(2);
    expect(tiles[1]).toHaveAttribute("data-state", "open");
    expect(tiles[1]).toHaveTextContent("Call 2Free");
    expect(tiles[1].className).toContain("border-dashed");
    expect(tiles[0]).toHaveAttribute("data-state", "on_call");
    expect(tiles[0]).toHaveTextContent("Call 1Talking");
    expect(tiles[0].className).not.toContain("border-dashed");
    for (const t of tiles) expect(t.className).not.toMatch(/rounded-(full|xl|2xl|lg)/);
  });
  it("0 of 3 with every line open; all busy is '3 of 3'", () => {
    draw({ total: 3, inUse: 0, lines: [1, 2, 3].map((n) => ({ n, state: "open" as const })) });
    expect(screen.getByText("0 talking now, up to 3")).toBeInTheDocument();
    cleanup();
    draw({ total: 3, inUse: 3, lines: [1, 2, 3].map((n) => ({ n, state: "on_call" as const })) });
    expect(screen.getByText("3 talking now, up to 3")).toBeInTheDocument();
    expect(document.querySelectorAll('[data-state="on_call"]')).toHaveLength(3);
  });
  it("the busy-tone sentence is a neutral notice: a grey dot and one sentence, no box", () => {
    const { container } = draw(MOCK_LINES);
    const note = container.querySelector('[data-part="once-note"]') as HTMLElement;
    expect(note).toHaveTextContent("If one more person calls while all are talking, their call does not get through.");
    expect(note.querySelector(".rounded-full")).not.toBeNull();
    expect(note.className).not.toMatch(/border|bg-(info|amber|red|green)|rounded-(lg|xl)/);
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
