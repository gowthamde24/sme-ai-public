import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: nav.refresh, push: nav.push }) }));
// the orb is a canvas: a plain stand-in here
vi.mock("@/components/v2/LazyAssistantOrb", () => ({ AssistantOrb: () => <span data-orb /> }));
// the lazy chunks are drawn at once in a unit test
vi.mock("./Lazy", async () => ({
  LiveStrip: (await import("./LiveStrip")).LiveStrip,
  PanelIslands: (await import("./PanelIslands")).PanelIslands,
  Repoll: () => <span data-repoll />,
}));
vi.mock("./LazyLive", async () => ({ LiveControls: (await import("./LiveControls")).LiveControls }));
vi.mock("../LazyBookFromCall", async () => ({ BookFromCallForm: (await import("../BookFromCall")).BookFromCallForm }));
vi.mock("../CallClient", () => ({
  EndCall: ({ end }: { end: () => Promise<unknown> }) => <button type="button" onClick={() => void end()}>End call</button>,
  TakeOver: ({ url }: { url: string }) => <button type="button" data-url={url}>Take over (you talk)</button>,
  Repoll: () => null,
}));

import { wordsFor } from "@/i18n/app-words";
import { parseCallDetail, parseCallRow, type CallRow } from "@/lib/api/calls";
import { parseTimeline } from "@/lib/api/customer-timeline";
import { callsHref, parseCallsQuery } from "@/lib/calls/filter";

import { CallPanel } from "./CallPanel";
import { CallsFilters } from "./CallsFilters";
import { CallsSearch } from "./CallsSearch";
import { CallsTable } from "./CallsTable";
import { CallsV6 } from "./CallsV6";
import { LiveControls } from "./LiveControls";
import { LiveStrip } from "./LiveStrip";

/** Design system v6: the Calls page and its pieces (search and chips, table, live strip, right panel). */
const W = wordsFor("en", ["calls6.", "cb.", "ph.", "outcome.cat.", "outcome.result.", "dst.teach", "today.err."], ["dta.btn.working", "lsrc.copy", "lsrc.copied"]);
const BASE = "/app/tenants/11111111-1111-4111-8111-111111111111";
const L = "22222222-2222-4222-8222-222222222222";
const Q = "44444444-4444-4444-8444-444444444444";
const id = (n: number) => `33333333-3333-4333-8333-3333333333${String(10 + n)}`;
const when = (iso: string) => iso.slice(5, 16).replace("T", " ");
const base = { direction: "inbound", state: "completed", live: false, who: "Lakshmi", language: "te", created_at: "2026-11-12T05:00:00Z", elapsed_s: 126, outcome: "positive", category: "visit_booked", summary_short: null, lead_id: L, sandbox: false, cost_paise: 450 };
const row = (n: number, over: Record<string, unknown> = {}): CallRow => parseCallRow({ ...base, id: id(n), ...over }) as CallRow;
const ROWS = [
  row(1, { live: true, state: "in_progress", answered_at: "2026-11-13T04:00:00Z", elapsed_s: 42, outcome: null, category: null, who: "Ravi Kumar", cost_paise: undefined }),
  row(2),
  row(3, { who: "Sita", state: "no_answer", outcome: null, category: null, elapsed_s: 0, cost_paise: 0 }),
  row(4, { who: "+91 98480 12345", state: "refused", refuse_reason: "outside_hours", outcome: null, category: null, elapsed_s: 0 }),
  row(5, { who: "Unknown caller", state: "refused", refuse_reason: "blocked_caller", outcome: null, category: null, elapsed_s: 0, direction: "outbound" }),
];
const NOW = Date.parse("2026-11-13T06:00:00Z");
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  nav.refresh.mockReset();
});

describe("the search, the chips and the dropdowns", () => {
  const q = parseCallsQuery({});
  const counts = { all: 5, completed: 1, asked_person: 0, cut_short: 0, transferred: 0, no_answer: 1, rejected: 1, spam: 1, live: 1 };
  it("a search box at the heading that asks for a name, a number or a summary, keeps the other filters, and is read to screen readers with its limit", () => {
    render(<CallsSearch words={W} base={BASE} query={parseCallsQuery({ status: "spam", when: "7d", line: "l1", q: "ravi" })} />);
    const form = screen.getByRole("search");
    expect(form).toHaveAttribute("action", `${BASE}/calls`);
    expect(within(form).getByPlaceholderText("Search the list: name, number, summary")).toHaveValue("ravi");
    expect([...form.querySelectorAll("input[type=hidden]")].map((i) => `${(i as HTMLInputElement).name}=${(i as HTMLInputElement).value}`)).toEqual(["status=spam", "when=7d", "line=l1"]);
    expect(within(form).getByText(/exact words said on a call are not searched yet/)).toHaveClass("sr-only");
    expect(within(form).getByRole("button", { name: "Search" })).toHaveAttribute("type", "submit");
  });
  it("eight chips with their counts, the current one marked, each a link that keeps the query", () => {
    render(<CallsFilters words={W} base={BASE} query={parseCallsQuery({ status: "no_answer", q: "sita" })} counts={counts} lines={[]} />);
    const nav7 = screen.getByRole("navigation", { name: "Filter calls by status" });
    const chips = [...nav7.querySelectorAll("a")];
    expect(chips.map((a) => a.textContent)).toEqual(["All5", "Completed1", "Asked for a person0", "Ended early0", "No answer1", "Rejected1", "Spam1", "Live1"]);
    expect(chips.filter((a) => a.getAttribute("aria-current") === "true").map((a) => a.dataset.chip)).toEqual(["no_answer"]);
    expect(chips[1]).toHaveAttribute("href", `${BASE}/calls?status=completed&q=sita`);
    expect(chips[0]).toHaveAttribute("href", `${BASE}/calls?q=sita`);
    expect(nav7.querySelectorAll("[data-status]")).toHaveLength(7);
  });
  it("a date dropdown and a number dropdown (empty until the API labels the numbers)", () => {
    render(<CallsFilters words={W} base={BASE} query={q} counts={counts} lines={[]} />);
    const when7 = document.querySelector('[data-part="calls-when"]') as HTMLElement;
    expect(when7).toHaveTextContent("Any time");
    expect([...when7.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual([`${BASE}/calls`, `${BASE}/calls?when=today`, `${BASE}/calls?when=7d`, `${BASE}/calls?when=30d`]);
    expect(document.querySelector('[data-part="calls-line"]')).toHaveTextContent("All numbers");
    expect(screen.getByText(/Your numbers are listed here/)).toBeInTheDocument();
    cleanup();
    render(<CallsFilters words={W} base={BASE} query={parseCallsQuery({ line: "l2" })} counts={counts} lines={[{ id: "l1", label: "Main ••••• 90129" }, { id: "l2", label: "Shop" }]} />);
    expect(document.querySelector('[data-part="calls-line"]')).toHaveTextContent("Shop");
    expect(document.querySelector('[data-part="calls-line"] a[aria-current="true"]')).toHaveAttribute("href", `${BASE}/calls?line=l2`);
  });
});

describe("the table", () => {
  it("has the six columns; each row: who and in/out, the outcome sentence, a status pill only for an exception, length, cost in rupees, time", () => {
    render(<CallsTable words={W} base={BASE} query={parseCallsQuery({})} items={ROWS} selectedId={null} when={when} />);
    expect(screen.getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Customer", "What happened", "Status", "Duration", "Cost", "Time"]);
    const r2 = document.querySelector(`[data-call="${id(2)}"]`) as HTMLElement;
    expect(within(r2).getByRole("button", { name: "Lakshmi" })).toHaveAttribute("aria-expanded", "false");
    expect(r2).toHaveTextContent("In");
    expect(r2).toHaveTextContent("Visit asked for"); // a call never saves a visit (app audit A1)
    expect(r2).not.toHaveTextContent("Completed"); // the normal state is silent (simplification rule 4)
    expect(r2).toHaveTextContent("2:06");
    expect(r2).toHaveTextContent("₹4.5");
    expect(r2).toHaveTextContent("11-12");
    expect(r2.querySelector('[data-status="completed"]')).toBeNull();
    const live = document.querySelector(`[data-call="${id(1)}"]`) as HTMLElement;
    expect(live.querySelector('[data-status="live"]')).toHaveTextContent("Live");
    expect(live).toHaveTextContent("0:42");
    expect(live).toHaveTextContent("—"); // no cost yet
  });
  it("says a no answer, a refusal with its reason, and a blocked caller as spam; an outgoing call says Out", () => {
    render(<CallsTable words={W} base={BASE} query={parseCallsQuery({})} items={ROWS} selectedId={null} when={when} />);
    expect(document.querySelector(`[data-call="${id(3)}"]`)).toHaveTextContent("No answer");
    expect(document.querySelector(`[data-call="${id(3)}"]`)).toHaveTextContent("₹0");
    expect(document.querySelector(`[data-call="${id(4)}"]`)).toHaveTextContent("Not called: outside the hours or days it may call.");
    expect(document.querySelector(`[data-call="${id(4)}"] [data-status="rejected"]`)).not.toBeNull();
    expect(document.querySelector(`[data-call="${id(5)}"] [data-status="spam"]`)).not.toBeNull();
    expect(document.querySelector(`[data-call="${id(5)}"]`)).toHaveTextContent("Out");
  });
  it("a test call says 'Test call' in the list too (both layouts: the table and the open list), not only once opened; a real call does not", () => {
    const items = [row(1, { test_call: true }), row(2, { sandbox: true }), row(3)];
    for (const open of ["", "1"]) {
      vi.stubEnv("CALLS_OPEN", open);
      render(<CallsTable words={W} base={BASE} query={parseCallsQuery({})} items={items} selectedId={null} when={when} />);
      expect(document.querySelector(`[data-call="${id(1)}"] [data-part="test-call"]`)).toHaveTextContent("Test call");
      expect(document.querySelector(`[data-call="${id(2)}"] [data-part="test-call"]`)).toHaveTextContent("Test call");
      expect(document.querySelector(`[data-call="${id(3)}"] [data-part="test-call"]`)).toBeNull();
      cleanup();
    }
    vi.unstubAllEnvs();
  });
  it.each(["", "1"])("a row is a button that opens the call right under it, a second press closes it, the filters stay (CALLS_OPEN=%s)", (flag) => {
    vi.stubEnv("CALLS_OPEN", flag);
    nav.push.mockReset();
    render(<CallsTable words={W} base={BASE} query={parseCallsQuery({ status: "all", when: "7d" })} items={ROWS} selectedId={id(2)} openPart={<div id={`call-open-${id(2)}`}>inside</div>} when={when} />);
    vi.unstubAllEnvs();
    const open = screen.getByRole("button", { name: "Lakshmi" });
    expect(open).toHaveAttribute("aria-expanded", "true");
    expect(open).toHaveAttribute("aria-controls", `call-open-${id(2)}`);
    expect(document.querySelectorAll('[aria-expanded="true"]')).toHaveLength(1);
    const rowEl = document.querySelector(`[data-call="${id(2)}"]`) as HTMLElement;
    expect(flag ? rowEl : rowEl.nextElementSibling).toHaveTextContent("inside"); // under its own row, before the next one
    fireEvent.click(open);
    expect(nav.push).toHaveBeenLastCalledWith(`${BASE}/calls?when=7d`, { scroll: false });
    const shut = screen.getByRole("button", { name: "Sita" });
    expect(shut).toHaveAttribute("aria-expanded", "false");
    expect(shut).not.toHaveAttribute("aria-controls");
    fireEvent.click(shut);
    expect(nav.push).toHaveBeenLastCalledWith(`${BASE}/calls/${id(3)}?when=7d`, { scroll: false });
  });
  it("the row that was pressed has the focus after the page is drawn again (opening and closing change the address); a call opened from a link comes into view", () => {
    vi.stubEnv("CALLS_OPEN", "1");
    const into = vi.fn();
    const table = (sel: string | null) => <CallsTable words={W} base={BASE} query={parseCallsQuery({})} items={ROWS} selectedId={sel} when={when} />;
    render(table(null));
    fireEvent.click(screen.getByRole("button", { name: "Sita" }));
    cleanup();
    Element.prototype.scrollIntoView = into;
    render(table(id(3)));
    vi.unstubAllEnvs();
    expect(screen.getByRole("button", { name: "Sita" })).toHaveFocus();
    expect(into).toHaveBeenCalledWith({ block: "start" }); // (jsdom puts every row at 0, behind the top bar)
    Reflect.deleteProperty(Element.prototype, "scrollIntoView");
  });
  it("a call among the later rows starts with those rows shown, in both layouts", () => {
    const many = Array.from({ length: 30 }, (_, i) => row(i + 1, { who: `Caller ${i + 1}` }));
    for (const flag of ["", "1"]) {
      vi.stubEnv("CALLS_OPEN", flag);
      render(<CallsTable words={W} base={BASE} query={parseCallsQuery({})} items={many} selectedId={id(25)} when={when} />);
      expect(screen.getByRole("button", { name: "Caller 25" })).toHaveAttribute("aria-expanded", "true");
      cleanup();
      render(<CallsTable words={W} base={BASE} query={parseCallsQuery({})} items={many} selectedId={null} when={when} />);
      expect(screen.queryByRole("button", { name: "Caller 25" })).toBeNull();
      cleanup();
    }
    vi.unstubAllEnvs();
  });
  it("prefers the API's own sentence and status", () => {
    const r = row(6, { outcome_sentence: "Booked Saturday for 20 Kanchi sarees.", status: "transferred" });
    render(<CallsTable words={W} base={BASE} query={parseCallsQuery({})} items={[r]} selectedId={null} when={when} />);
    expect(screen.getByText("Booked Saturday for 20 Kanchi sarees.")).toBeInTheDocument();
    expect(document.querySelector('[data-status="transferred"]')).toHaveTextContent("Transferred");
  });
});

describe("the job's good-lead result (qualification.md)", () => {
  it("a call that has a result shows a second pill beside its status, in words; one without shows none; an odd word is dropped", () => {
    const items = [row(2, { qualification: "qualified" }), row(3, { who: "Sita", state: "no_answer", outcome: null, category: null, elapsed_s: 0, qualification: "unclear" }), row(4, { qualification: "rejected" }), row(5, { qualification: "maybe" }), row(6)];
    expect(items.map((c) => c.qualification ?? null)).toEqual(["qualified", "unclear", "rejected", null, null]);
    render(<CallsTable words={W} base={BASE} query={parseCallsQuery({})} items={items} selectedId={null} when={when} />);
    const of = (n: number) => [...document.querySelectorAll(`[data-call="${id(n)}"] [data-qualification]`)].map((e) => `${e.getAttribute("data-qualification")}:${e.textContent}`);
    expect(of(2)).toEqual(["qualified:Good lead"]);
    expect(of(3)).toEqual(["unclear:Not sure"]);
    expect(of(4)).toEqual(["rejected:Not a fit"]);
    expect(of(5)).toEqual([]);
    expect(of(6)).toEqual([]);
  });
  it("the call panel says it next to the status", () => {
    const withResult = parseCallDetail({ ...base, id: id(2), summary: "x", qualification: "qualified", duration_s: 126, transcript: [] }, id(2));
    render(panel({ call: withResult }));
    expect(document.querySelector('[data-part="call-panel"] [data-qualification="qualified"]')).toHaveTextContent("Good lead");
  });
});

describe("what the customer answered (answers_labelled, qualification.md)", () => {
  const labelled = [{ key: "bhk", text: "Which size?", type: "choice", value: "2 BHK" }, { key: "budget", text: "Budget?", type: "number", value: 60, unit: "lakh" }, { key: "soon", text: "Can you visit this week?", type: "yesno", value: true }, { key: "bad", text: "", type: "text", value: "x" }, { key: "weird", text: "?", type: "other", value: 1 }];
  it("each checked answer under its question words as they were at the call: a number with its unit, yes or no in words; an odd one is dropped", () => {
    const d = parseCallDetail({ ...base, id: id(2), summary: "x", duration_s: 126, transcript: [], answers_labelled: labelled }, id(2));
    expect(d.answersLabelled?.map((a) => a.key)).toEqual(["bhk", "budget", "soon"]);
    render(panel({ call: d }));
    const rows = [...document.querySelectorAll('[data-part="call-answers"] > div')].map((e) => e.textContent);
    expect(rows).toEqual(["Which size?2 BHK", "Budget?60 lakh", "Can you visit this week?Yes"]);
  });
  it("without them (the API is without them, null, or none were answered) the panel is as it was", () => {
    for (const extra of [{}, { answers_labelled: null }, { answers_labelled: [] }]) {
      cleanup();
      render(panel({ call: parseCallDetail({ ...base, id: id(2), summary: "x", duration_s: 126, transcript: [], ...extra }, id(2)) }));
      expect(document.querySelector('[data-part="call-answers"]')).toBeNull();
    }
  });
});

describe("the live strip", () => {
  it("the real circle, 'N live now', each caller as 'name · outbound · 0:42' with a timer that counts on, and 'Open <first name>'; no Listen", () => {
    vi.useFakeTimers();
    render(<LiveStrip words={W} calls={[{ id: id(1), who: "Ravi Kumar", direction: "outbound", elapsedS: 42, answered: true, href: `${BASE}/calls/${id(1)}` }, { id: id(2), who: "Sita", direction: "inbound", elapsedS: 0, answered: false, href: `${BASE}/calls/${id(2)}` }]} />);
    const strip = document.querySelector('[data-part="live-strip"]') as HTMLElement;
    expect(strip.querySelector("[data-orb]")).not.toBeNull();
    expect(within(strip).getByRole("status")).toHaveTextContent("2 live now");
    const first = strip.querySelector(`[data-live-call="${id(1)}"]`) as HTMLElement;
    expect(first).toHaveTextContent("Ravi Kumar · outbound · 0:42");
    expect(strip.querySelector(`[data-live-call="${id(2)}"]`)).toHaveTextContent("Sita · incoming · Ringing");
    expect(within(strip).getByRole("link", { name: "Open Ravi Kumar" })).toHaveAttribute("href", `${BASE}/calls/${id(1)}`);
    expect(within(strip).getByRole("link", { name: "Sita" })).toHaveAttribute("href", `${BASE}/calls/${id(2)}`);
    expect(within(strip).queryByRole("button")).toBeNull(); // no Listen: the API cannot stream a call, and a control that does nothing is not shown (owner, 2 Dec 2026)
    act(() => void vi.advanceTimersByTime(3000));
    expect(first).toHaveTextContent("0:45");
  });
  it("a fresh reading of the page starts the strip's own count again: the seconds on screen are never counted twice (strip 1:06 beside list 0:40, 22 Dec)", () => {
    vi.useFakeTimers();
    const call = (elapsedS: number) => [{ id: id(1), who: "Ravi", direction: "outbound" as const, elapsedS, answered: true, href: "/x" }];
    const { rerender } = render(<LiveStrip words={W} calls={call(10)} />);
    const row = document.querySelector(`[data-live-call="${id(1)}"]`) as HTMLElement;
    act(() => void vi.advanceTimersByTime(5000));
    expect(row).toHaveTextContent("0:15");
    rerender(<LiveStrip words={W} calls={call(15)} />); // the page read itself again: the API's seconds already hold those 5
    expect(row).toHaveTextContent("0:15");
    act(() => void vi.advanceTimersByTime(2000));
    expect(row).toHaveTextContent("0:17");
    rerender(<LiveStrip words={W} calls={call(17)} />);
    expect(row).toHaveTextContent("0:17");
  });
  it("there is no Listen control and no \"sample\" note: nothing in the strip pretends to play a call", () => {
    render(<LiveStrip words={W} calls={[{ id: id(1), who: "Ravi", direction: "inbound", elapsedS: 1, answered: true, href: "/x" }]} />);
    expect(screen.queryByRole("button", { name: /Listen/ })).toBeNull();
    expect(screen.queryByText(/is a sample here/)).toBeNull();
    expect(document.querySelector("audio")).toBeNull();
  });
  it("draws nothing when no call is live", () => {
    const { container } = render(<LiveStrip words={W} calls={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});

const DETAIL = parseCallDetail({ ...base, id: id(2), summary: "Lakshmi wants 20 Kanchi silk sarees and will visit on Saturday.", captured: { visit_day: "Saturday" }, duration_s: 126, transcript: [{ who: "assistant", text: "Namaste! I am the AI assistant of Demo Silks.", t: 1, text_en: null }, { who: "caller", text: "అవును, కంచి పట్టు చీరలు కావాలి.", t: 5, text_en: "Yes, I want Kanchi silk sarees." }, { who: "assistant", text: "We open at 9.", t: 9 }], correction: null }, id(2));
const TL = parseTimeline({ items: [{ kind: "quote", at: "2026-11-12T06:00:00Z", text: "Quote 12", target: { type: "quote", id: Q }, detail: { status: "draft", total_paise: 4_500_000 } }] }).items;
const teach = () => ({ save: vi.fn(async () => ({ ok: true as const, id: "55555555-5555-4555-8555-555555555555" })), undo: vi.fn(async () => ({ ok: true as const })) });
const panel = (over: Partial<React.ComponentProps<typeof CallPanel>> = {}) => (
  <CallPanel words={W} base={BASE} query={parseCallsQuery({ status: "completed" })} call={DETAIL} timeline={TL} when={when} language="Telugu" canRead teach={teach()} approve={async () => ({ ok: true as const, message: "Approved. Nothing was sent. Open it in WhatsApp to send it yourself." })} liveControls={null} {...over} />
);

describe("Edit name on an opened call", () => {
  it("stands on top of the call when the page gives it, and nowhere otherwise", () => {
    const { rerender } = render(panel({ editName: <button type="button">Edit name</button> }));
    expect(screen.getByRole("button", { name: "Edit name" }).closest("header")).not.toBeNull();
    rerender(panel());
    expect(screen.queryByRole("button", { name: "Edit name" })).toBeNull();
  });
  it("and the refusal question stands on the same opened call, naming the caller by the (corrected) name", () => {
    const withCheck = { ...DETAIL, refusalCheck: { state: "open" as const, line: null, holdsCalls: true, callsNow: null, people: [], canAnswer: true, answeredAt: null } };
    render(panel({ call: withCheck, editName: <button type="button">Edit name</button>, refusal: async () => ({ ok: true as const, answer: "fine" as const, onDoNotCall: false }), words: { ...W, ...wordsFor("en", ["calls6.refusal."]) } }));
    expect(screen.getByRole("button", { name: "Edit name" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "They asked not to be called" })).toBeInTheDocument();
    expect(screen.getByText(`This is about: ${DETAIL.who}.`)).toBeInTheDocument();
  });
});

describe("Book this visit in the panel (C1, 22 Dec 2026)", () => {
  const asked = { at: "2026-11-15T05:30:00Z", day_text: "Saturday", time_text: null, bookable: true, reason: null };
  const withAsked = (va: unknown, over: Record<string, unknown> = {}) => parseCallDetail({ ...base, id: id(2), lead_id: null, category: "visit_asked", name: "Lakshmi", captured: { visit_day: "Saturday" }, ...(va === undefined ? {} : { visit_asked: va }), ...over }, id(2));
  const bits = () => ({ book: vi.fn(async () => ({ ok: true as const, message: "Visit booked: Sat, 15 Nov, 11:00", existing: null })), slots: vi.fn(async (date: string) => ({ ok: true as const, slots: (await import("@/lib/api/visits-fixtures")).slotsJson(date) })) });
  const W2 = { ...W, ...wordsFor("en", ["visits.slot.", "visits.closed."]) };
  it("a bookable call and a role that may book: the button in the visit card; the form preselects the agreed time and books", async () => {
    const b = bits();
    render(panel({ words: W2, call: withAsked(asked), timeline: null, bookVisit: b, now: NOW }));
    const card = document.querySelector('[data-outcome="visit"]') as HTMLElement;
    expect(card).toHaveTextContent("Asked for a visit");
    await act(async () => fireEvent.click(within(card).getByRole("button", { name: "Book this visit" })));
    expect(within(card).getByLabelText("Name")).toHaveValue("Lakshmi");
    await within(card).findByRole("button", { name: /^11 am/ });
    await act(async () => fireEvent.click(within(card).getByRole("button", { name: "Book visit" })));
    expect(b.book).toHaveBeenCalledWith({ callId: id(2), date: "2026-11-15", slot: "11:00", name: "Lakshmi" });
    expect(within(card).getByRole("status")).toHaveTextContent("Visit booked: Sat, 15 Nov, 11:00");
  });
  it("a role that may not book (no actions): no button", () => {
    render(panel({ call: withAsked(asked), timeline: null, bookVisit: null }));
    expect(screen.queryByRole("button", { name: "Book this visit" })).toBeNull();
  });
  it("a test call (every staging call): the reason, no button; already booked reads 'Visit booked' without a second line", () => {
    render(panel({ call: withAsked({ ...asked, bookable: false, reason: "test_call" }), timeline: null, bookVisit: bits() }));
    expect(screen.getByText("This was a test call, so there is no visit to book.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Book this visit" })).toBeNull();
    cleanup();
    render(panel({ call: withAsked({ ...asked, bookable: false, reason: "already_booked" }), timeline: null, bookVisit: bits() }));
    expect(document.querySelector('[data-outcome="visit"]')).toHaveTextContent(/^Visit booked/);
    expect(screen.queryByText("A visit is already booked from this call.")).toBeNull();
  });
  it("an older API (no visit_asked): the card of before, no button", () => {
    render(panel({ call: withAsked(undefined), timeline: null, bookVisit: bits() }));
    expect(document.querySelector('[data-outcome="visit"]')).toHaveTextContent("Asked for a visit");
    expect(screen.queryByRole("button", { name: "Book this visit" })).toBeNull();
    expect(document.querySelector('[data-part^="book-visit"]')).toBeNull();
  });
  it("a call that left a quote and asked for a visit: the button under the quote", () => {
    render(panel({ call: withAsked(asked), timeline: TL, bookVisit: bits() }));
    expect(document.querySelector('[data-outcome="quote"]')).not.toBeNull();
    expect(screen.getByRole("button", { name: "Book this visit" })).toBeInTheDocument();
  });
});

describe("the opened call, finished", () => {
  it("who, when, the status pill, what happened (the sentence, then the summary)", () => {
    render(panel());
    const p = document.querySelector('[data-part="call-panel"]') as HTMLElement;
    expect(within(p).getByRole("heading", { level: 2, name: "Lakshmi" })).toBeInTheDocument();
    expect(p.querySelector('[data-status="completed"]')).toHaveTextContent("Completed");
    const sum = p.querySelector('[data-part="call-summary"]') as HTMLElement;
    expect(sum).toHaveTextContent("Summary: Lakshmi wants 20 Kanchi silk sarees and will visit on Saturday.");
    expect(sum).not.toHaveTextContent("Visit asked for"); // the outcome card says what comes next
    cleanup();
    render(panel({ timeline: null, call: parseCallDetail({ ...base, id: id(2), category: "interested", outcome_sentence: "Interested.", summary: "Asked about colours.", captured: {}, transcript: [], correction: null }, id(2)) }));
    expect(document.querySelector('[data-part="call-summary"]')).toHaveTextContent("Interested.");
    cleanup();
    render(panel());
    const again = document.querySelector('[data-part="call-panel"]') as HTMLElement;
    expect(again).toHaveTextContent("Telugu");
    expect(again).toHaveTextContent("2:06");
    nav.push.mockReset();
    fireEvent.click(within(again).getByRole("button", { name: "Close" }));
    expect(nav.push).toHaveBeenCalledWith(`${BASE}/calls?status=completed`, { scroll: false });
  });
  it("the caller's number (C1, 1 Dec 2026): in its own section with the tap-to-call link; a call that asked for a person and has none says so; a call that did not says nothing", () => {
    const asked = (extra: Record<string, unknown>) => parseCallDetail({ ...base, id: id(2), direction: "inbound", state: "completed", end_reason: "handover", summary: "x", captured: {}, transcript: null, ...extra }, id(2));
    const { rerender } = render(panel({ call: asked({ call_back: { phone: "+919876543210", on_do_not_call: false, expires_at: "2026-12-15T10:00:00Z" } }), lang: "en" }));
    const sec = document.querySelector('[data-part="call-callback"]') as HTMLElement;
    expect(within(sec).getByRole("link", { name: "Call +91 98765 43210" })).toHaveAttribute("href", "tel:+919876543210");
    expect(within(sec).getByRole("button", { name: "Copy" })).toBeInTheDocument();
    expect(sec).not.toHaveTextContent("Kept so you can call them back"); // behind the small "i"
    const why = within(sec).getByRole("button", { name: "How long this number is kept" });
    expect(why).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(why);
    expect(why).toHaveAttribute("aria-expanded", "true");
    expect(document.getElementById(why.getAttribute("aria-controls")!)).toHaveTextContent("Kept so you can call them back");
    rerender(panel({ call: asked({ call_back: null }) }));
    expect(document.querySelector('[data-part="call-callback"]')).toHaveTextContent("No number: the caller hid it, or this is older than 14 days.");
    rerender(panel({ call: asked({ call_back: null, end_reason: null }) }));
    expect(document.querySelector('[data-part="call-callback"]')?.textContent ?? "").not.toContain("No number");
    rerender(panel({ call: asked({}) }));
    expect(document.querySelector('[data-part="call-callback"]')).toBeNull();
  });
  it("the owner's correction comes first and is marked as theirs", () => {
    const corrected = parseCallDetail({ ...base, id: id(2), summary: "AI words.", captured: {}, transcript: null, correction: { summary: "Her words.", captured: {}, note: null, corrected_at: "2026-11-12T07:00:00Z" } }, id(2));
    render(panel({ call: corrected }));
    expect(document.querySelector('[data-part="call-summary"]')).toHaveTextContent("Her words.");
    expect(document.querySelector('[data-part="call-summary"]')).toHaveTextContent("You corrected this.");
  });
});

describe("the panel's lower part (outcome, recording, transcript, buttons)", () => {
  it("a quote waiting for the owner: Change and Approve; Approve says nothing was sent and then offers Open in WhatsApp", async () => {
    const assign = vi.fn();
    Object.defineProperty(window, "location", { configurable: true, value: { ...window.location, assign } }); // (Approve then opens WhatsApp through the quote's own route)
    render(panel());
    const card = document.querySelector('[data-part="call-outcome"]') as HTMLElement;
    expect(card).toHaveTextContent("Quote");
    expect(card).toHaveTextContent("₹45,000");
    expect(within(card).getByRole("link", { name: "Change" })).toHaveAttribute("href", `${BASE}/quotes/${Q}`);
    expect(card).toHaveTextContent("Approving sends nothing");
    expect(card.querySelector("a[href*='whatsapp']")).toBeNull();
    await act(async () => void fireEvent.click(within(card).getByRole("button", { name: "Approve" })));
    expect(card.querySelector('[role="status"]')).toHaveTextContent("Approved. Nothing was sent.");
    expect(card).toHaveTextContent("Quote approved");
    expect(assign).toHaveBeenCalledWith(`${BASE}/quotes/${Q}/whatsapp`);
    expect(card.querySelector("[data-part='quote-whatsapp']")).toHaveAttribute("href", `${BASE}/quotes/${Q}/whatsapp`);
    expect(within(card).queryByRole("button", { name: "Approve" })).toBeNull();
  });
  it("a refused approval says why and, for the missing second factor, links to Security", async () => {
    render(panel({ approve: async () => ({ ok: false as const, error: "Set up your authenticator app first.", mfa: true }) }));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Approve" })));
    expect(screen.getByRole("alert")).toHaveTextContent("Set up your authenticator app first.");
    expect(screen.getByRole("link", { name: "Set up your security app" })).toHaveAttribute("href", "/app/security");
    expect(screen.getByRole("button", { name: "Approve" })).toBeInTheDocument(); // can try again
  });
  it("Sales cannot approve: there is no Approve button, the quote is still shown", () => {
    render(panel({ approve: null }));
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    expect(document.querySelector('[data-part="call-outcome"]')).toHaveTextContent("₹45,000");
  });
  it("a visit asked for and a call back are cards of their own; 'booked' only with a real visit row (a call never saves one: app audit A1)", () => {
    render(panel({ timeline: [] }));
    expect(document.querySelector('[data-outcome="visit"]')).toHaveTextContent("Asked for a visit: Saturday");
    expect(document.querySelector('[data-outcome="visit"]')).not.toHaveTextContent("booked");
    expect(within(document.querySelector('[data-outcome="visit"]') as HTMLElement).getByRole("link", { name: "Open visits" })).toHaveAttribute("href", `${BASE}/visits`);
    cleanup();
    render(panel({ timeline: [], call: parseCallDetail({ ...base, id: id(2), category: "call_back_later", captured: {}, transcript: [], correction: null }, id(2)) }));
    expect(document.querySelector('[data-outcome="callback"]')).toHaveTextContent("The caller asked to be called back");
  });
  it("the transcript has Teach this on EVERY assistant line (source call), none on the caller's", async () => {
    const t = teach();
    render(panel({ teach: t }));
    const tr = document.querySelector('[data-part="call-transcript"]') as HTMLElement;
    expect(tr.querySelectorAll('[data-who="assistant"]')).toHaveLength(2);
    expect(tr.querySelectorAll('[data-who="assistant"] [data-part="teach"]')).toHaveLength(2);
    expect(tr.querySelectorAll('[data-who="caller"] [data-part="teach"]')).toHaveLength(0);
    expect(tr).toHaveTextContent("Yes, I want Kanchi silk sarees."); // the English line under a line that is not English
    const lastTeach = tr.querySelectorAll('[data-who="assistant"] [data-part="teach"]')[1] as HTMLElement;
    fireEvent.click(within(lastTeach).getByRole("button", { name: /Teach this/ }));
    fireEvent.change(within(lastTeach).getByRole("textbox"), { target: { value: "We open at 10 am." } });
    await act(async () => void fireEvent.click(within(lastTeach).getByRole("button", { name: "Save to Knowledge" })));
    expect(t.save).toHaveBeenCalledWith({ source: "call", sourceId: id(2), lineIndex: 2, answer: "We open at 10 am." });
  });
  it("Teach this shows only for the line that is pointed at, focused or tapped; it is always in the tab order", () => {
    render(panel());
    const slots = () => [...document.querySelectorAll('[data-part="teach-slot"]')].map((e) => e.getAttribute("data-on"));
    const ours = document.querySelectorAll('[data-part="call-transcript"] [data-who="assistant"]');
    expect(slots()).toEqual(["0", "0"]);
    expect(within(ours[0] as HTMLElement).getByRole("button", { name: /Teach this/ })).not.toHaveAttribute("tabindex", "-1");
    fireEvent.mouseEnter(ours[0]);
    expect(slots()).toEqual(["1", "0"]);
    fireEvent.mouseLeave(ours[0]);
    expect(slots()).toEqual(["0", "0"]);
    act(() => within(ours[1] as HTMLElement).getByRole("button", { name: /Teach this/ }).focus()); // the keyboard
    expect(slots()).toEqual(["0", "1"]);
    fireEvent.click(ours[0]); // a tap on the message
    expect(slots()).toEqual(["1", "0"]);
  });
  it("the assistant's words are the green ones (right), the caller's the white ones (left), in the colours of Conversations", () => {
    render(panel());
    const box = (who: string) => document.querySelector(`[data-part="call-transcript"] [data-who="${who}"] > div`) as HTMLElement;
    expect(box("assistant")).toHaveClass("bg-(--chat-out)");
    expect(box("caller")).toHaveClass("bg-(--chat-in)");
    expect(box("assistant").parentElement).toHaveClass("flex-row-reverse");
    expect(box("caller").parentElement).not.toHaveClass("flex-row-reverse");
  });
  it("a long conversation scrolls inside (reachable by keyboard) and Expand shows it whole; a short one has no Expand", () => {
    render(panel());
    expect(screen.queryByRole("button", { name: "Expand" })).toBeNull();
    cleanup();
    const transcript = Array.from({ length: 24 }, (_, i) => ({ who: i % 2 ? "caller" : "assistant", text: `Line ${i}`, t: i }));
    render(panel({ call: parseCallDetail({ ...base, id: id(2), transcript, correction: null }, id(2)) }));
    const box = document.querySelector('[data-part="call-lines"]') as HTMLElement;
    expect(box).toHaveClass("overflow-y-auto");
    expect(box).toHaveAttribute("tabindex", "0");
    const b = screen.getByRole("button", { name: "Expand" });
    expect(b).toHaveAttribute("aria-controls", box.id);
    fireEvent.click(b);
    expect(box).not.toHaveClass("overflow-y-auto");
    expect(screen.getByRole("button", { name: "Make smaller" })).toHaveAttribute("aria-expanded", "true");
  });
  it("the side column (outcome, then summary) comes before the conversation in the markup, so a phone shows it first", () => {
    render(panel({ timeline: [] }));
    const order = [...document.querySelectorAll('[data-part="call-outcome"], [data-part="call-summary"], [data-part="call-transcript"]')].map((e) => e.getAttribute("data-part"));
    expect(order).toEqual(["call-outcome", "call-summary", "call-transcript"]);
  });
  it("no Teach this for someone who may not teach; a Sales person is told the transcript is not theirs", () => {
    render(panel({ teach: null }));
    expect(document.querySelectorAll('[data-part="teach"]')).toHaveLength(0);
    cleanup();
    render(panel({ canRead: false, call: parseCallDetail({ ...base, id: id(2), transcript: null, correction: null }, id(2)) }));
    expect(screen.getByText(/Only the owner and admins read what is said/)).toBeInTheDocument();
  });
  it("draws no recording player on any call: call sound is not stored, so there is nothing to play (1 Dec 2026)", () => {
    render(panel());
    expect(document.querySelector('[data-part="call-recording"]')).toBeNull();
    expect(document.querySelector("audio, progress")).toBeNull();
    expect(screen.queryByRole("button", { name: /^(Play|Pause)$/ })).toBeNull();
    expect(document.body.textContent).not.toMatch(/Sample player|nothing to hear/i);
  });
  it("has no Call back button (nothing is called from this panel); WhatsApp opens the customer's chat here, never a number; Open customer", () => {
    render(panel());
    const acts = document.querySelector('[data-part="call-actions"]') as HTMLElement;
    expect(within(acts).getByRole("link", { name: "WhatsApp" })).toHaveAttribute("href", `${BASE}/chats/${L}`);
    expect(within(acts).getByRole("link", { name: "Open customer" })).toHaveAttribute("href", `${BASE}/customers/${L}`);
    expect(within(acts).queryByRole("button")).toBeNull();
    expect(acts.innerHTML).not.toMatch(/wa\.me|tel:|\+91\d/);
  });
  it("a call with no customer has no customer buttons", () => {
    render(panel({ call: parseCallDetail({ ...base, id: id(2), lead_id: null, transcript: [], correction: null }, id(2)), timeline: null }));
    expect(screen.queryByRole("link", { name: "Open customer" })).toBeNull();
    expect(screen.queryByRole("link", { name: "WhatsApp" })).toBeNull();
  });
});

describe("the live panel", () => {
  const LIVE = parseCallDetail({ ...base, who: "Ravi Kumar", id: id(1), live: true, state: "in_progress", answered_at: "2026-11-13T04:00:00Z", elapsed_s: 42, transcript: [{ who: "assistant", text: "Namaste!", t: 1 }, { who: "caller", text: "Hello", t: 3 }], correction: null, can_take_over: true, category: null, outcome: null }, id(1));
  const controls = (over = {}) => ({ whisper: vi.fn(async () => ({ ok: true as const })), end: vi.fn(async () => ({ ok: true as const })), takeOver: { url: "wss://example.test/take-over", tokenUrl: `${BASE}/calls/${id(1)}/take-over-token` }, ringing: false, ...over });
  it("the orb, the clock, what is being said, and Whisper, Take over, End; no Listen, no Teach this, no recording", async () => {
    render(panel({ call: LIVE, timeline: null, liveControls: controls() }));
    const p = document.querySelector('[data-part="call-panel"]') as HTMLElement;
    expect(p).toHaveAttribute("data-live", "1");
    expect(p.querySelector("[data-orb]")).not.toBeNull();
    expect(p.querySelector('[data-part="call-clock"]')).toHaveTextContent("0:42");
    expect(p.querySelector('[data-status="live"]')).toHaveTextContent("Live");
    expect(p).toHaveTextContent("Being said now");
    const ctl = p.querySelector('[data-part="live-controls"]') as HTMLElement;
    expect(within(ctl).queryByRole("button", { name: /Listen/ })).toBeNull();
    expect(within(ctl).getByRole("button", { name: "Take over (you talk)" })).toBeInTheDocument();
    expect(within(ctl).getByRole("button", { name: "End call" })).toBeInTheDocument();
    expect(within(ctl).getByLabelText("Whisper to your assistant")).toBeInTheDocument();
    expect(within(ctl).getByText("If the assistant is answering a stop request or a question about who it is, it will skip your note: send it again after.")).toBeInTheDocument();
    expect(p.querySelectorAll('[data-part="teach"]')).toHaveLength(0);
    expect(p.querySelector('[data-part="call-recording"]')).toBeNull();
    expect(p.querySelector('[data-part="call-actions"]')).toBeNull();
  });
  it("Whisper sends the words through the action, says it was SENT (never 'used'), lists it and reads the call again at once", async () => {
    nav.refresh.mockClear();
    const c = controls();
    render(<LiveControls words={W} {...c} />);
    fireEvent.change(screen.getByLabelText("Whisper to your assistant"), { target: { value: "  Offer the Saturday visit " } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Whisper" })));
    expect(c.whisper).toHaveBeenCalledWith("Offer the Saturday visit");
    expect(screen.getByRole("status")).toHaveTextContent("Sent to your assistant. It follows it from its next sentence.");
    expect(screen.getByRole("status")).not.toHaveTextContent(/used|delivered|heard it/i);
    expect(screen.getByLabelText("Whisper to your assistant")).toHaveValue("");
    const list = document.querySelector('[data-part="whisper-list"]') as HTMLElement;
    expect(list).toHaveTextContent("You whispered (the caller does not hear this)");
    expect(list).toHaveTextContent("Offer the Saturday visit");
    expect(nav.refresh).toHaveBeenCalledTimes(1);
  });
  it("only the last five whispers stay listed (the API keeps five)", async () => {
    nav.refresh.mockClear();
    const c = controls();
    render(<LiveControls words={W} {...c} />);
    for (let i = 1; i <= 6; i++) {
      fireEvent.change(screen.getByLabelText("Whisper to your assistant"), { target: { value: `Note ${i}` } });
      await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Whisper" })));
    }
    const items = document.querySelectorAll('[data-part="whisper-list"] li');
    expect(items).toHaveLength(5);
    expect(items[0]).toHaveTextContent("Note 2");
    expect(items[4]).toHaveTextContent("Note 6");
  });
  it("a note the API refuses by its word list says so in its own plain sentence, not 'the call may have ended'", async () => {
    const c = controls({ whisper: vi.fn(async () => ({ ok: false as const, error: "not_accepted" })) });
    render(<LiveControls words={W} {...c} />);
    fireEvent.change(screen.getByLabelText("Whisper to your assistant"), { target: { value: "Say the price is 500" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Whisper" })));
    expect(screen.getByRole("alert")).toHaveTextContent("Not sent. Your assistant cannot take a price, a threat, a secret or a login as a whisper. Say it another way.");
    expect(screen.getByRole("alert")).not.toHaveTextContent("may have ended");
  });
  it("each reason of a refused note has its own sentence; honesty says the assistant always tells it is an AI, and an unknown group falls back to the general one", async () => {
    const lines: [string, RegExp][] = [["honesty", /always says it is an AI/], ["price", /cannot give your assistant a price/], ["pressure", /threaten the person/], ["secret", /a code, a PIN, a password/], ["scam", /bank, an office or another company/], ["advice", /medical or money advice/]];
    for (const [why, rx] of lines) {
      const c = controls({ whisper: vi.fn(async () => ({ ok: false as const, error: "not_accepted", why })) });
      const { unmount } = render(<LiveControls words={W} {...c} />);
      fireEvent.change(screen.getByLabelText("Whisper to your assistant"), { target: { value: "x" } });
      await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Whisper" })));
      expect(screen.getByRole("alert")).toHaveTextContent(rx);
      expect(screen.getByRole("alert")).toHaveTextContent(/^Not sent\./);
      unmount();
    }
    const c = controls({ whisper: vi.fn(async () => ({ ok: false as const, error: "not_accepted", why: "weird" })) });
    render(<LiveControls words={W} {...c} />);
    fireEvent.change(screen.getByLabelText("Whisper to your assistant"), { target: { value: "x" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Whisper" })));
    expect(screen.getByRole("alert")).toHaveTextContent("Your assistant cannot take a price, a threat, a secret or a login as a whisper");
  });
  it("a refused whisper is not listed and does not read the page", async () => {
    nav.refresh.mockClear();
    const bad = controls({ whisper: vi.fn(async () => ({ ok: false as const, error: "not_here" })) });
    render(<LiveControls words={W} {...bad} />);
    fireEvent.change(screen.getByLabelText("Whisper to your assistant"), { target: { value: "Late" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Whisper" })));
    expect(document.querySelector('[data-part="whisper-list"]')).toBeNull();
    expect(nav.refresh).not.toHaveBeenCalled();
  });
  it("a refused whisper says so, and the button waits for words", async () => {
    const c = controls({ whisper: vi.fn(async () => ({ ok: false as const, error: "not_here" })) });
    render(<LiveControls words={W} {...c} />);
    expect(screen.getByRole("button", { name: "Whisper" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Whisper to your assistant"), { target: { value: "Hi" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Whisper" })));
    expect(screen.getByRole("alert")).toHaveTextContent("Could not whisper");
  });
  it("a Sales person (or a call that is only ringing) gets no whisper, no take over, no end", () => {
    render(<LiveControls words={W} whisper={null} end={null} takeOver={null} ringing />);
    expect(screen.queryByLabelText("Whisper to your assistant")).toBeNull();
    expect(screen.queryByRole("button", { name: "End call" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Take over/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Listen/ })).toBeNull();
  });
});

describe("the Calls page", () => {
  const props = (over: Partial<React.ComponentProps<typeof CallsV6>> = {}): React.ComponentProps<typeof CallsV6> => ({
    words: W, lang: "en", base: BASE, query: parseCallsQuery({}), calls: ROWS, now: NOW, olderHref: null, selectedId: null, shortWhen: when, selected: null, when, language: "Telugu", canRead: true, teach: null, approve: null, liveControls: null,
    help: <i data-help />, testHref: `${BASE}/calls?test=1`, repoll: <b data-repoll />, ...over,
  });
  it("header, search, the live strip, chips with counts and the full-width table; nothing is open", () => {
    render(<CallsV6 {...props()} />);
    expect(screen.getByRole("heading", { level: 1, name: "Calls" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Make a test call" })).toHaveAttribute("href", `${BASE}/calls?test=1`);
    expect(document.querySelector('[data-part="live-strip"]')).toHaveTextContent("1 live now");
    expect(screen.getAllByRole("navigation", { name: "Filter calls by status" })).toHaveLength(1);
    expect(document.querySelector('[data-chip="all"]')).toHaveTextContent("5");
    expect(document.querySelector('[data-chip="completed"]')).toHaveTextContent("1");
    expect(document.querySelector('[data-chip="rejected"]')).toHaveTextContent("1");
    expect(document.querySelectorAll('[data-part="calls-table"] tbody tr')).toHaveLength(5);
    expect(document.querySelector('[data-part="call-panel"], [aria-expanded="true"]')).toBeNull();
    expect(document.querySelector('[class*="360px"]')).toBeNull(); // no right panel any more
    expect(document.querySelector("[data-help]")).not.toBeNull();
    expect(document.querySelector("[data-repoll]")).not.toBeNull();
  });
  it("a chip shows only that status, the counts follow the date and the search", () => {
    render(<CallsV6 {...props({ query: parseCallsQuery({ status: "no_answer" }) })} />);
    expect(document.querySelectorAll('[data-part="calls-table"] tbody tr')).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Sita" })).toBeInTheDocument();
    cleanup();
    render(<CallsV6 {...props({ query: parseCallsQuery({ q: "lakshmi" }) })} />);
    expect(document.querySelector('[data-chip="all"]')).toHaveTextContent("1");
    expect(document.querySelector('[data-chip="no_answer"]')).toHaveTextContent("0");
  });
  it("a search that matches nothing says so and offers to clear the filters", () => {
    render(<CallsV6 {...props({ query: parseCallsQuery({ q: "zzzz" }) })} />);
    expect(document.querySelector('[data-part="calls-none"]')).toHaveTextContent("No calls match");
    expect(screen.getByRole("link", { name: "Clear filters" })).toHaveAttribute("href", `${BASE}/calls`);
    expect(document.querySelector('[data-part="calls-table"]')).toBeNull();
  });
  it("no calls at all: the empty page shows its next step", () => {
    render(<CallsV6 {...props({ calls: [] })} />);
    expect(document.querySelector('[data-part="empty-next"]')).toHaveTextContent("No calls yet");
    expect(screen.getByRole("link", { name: "Make a test call" })).toBeInTheDocument();
    expect(document.querySelector('[data-part="calls-table"]')).toBeNull();
    cleanup();
    render(<CallsV6 {...props({ calls: [], testHref: null })} />);
    expect(screen.getByRole("link", { name: "Talk to your assistant" })).toHaveAttribute("href", `${BASE}/my-assistant`); // no test-call buttons (launch), or not the Owner: talk to it in the browser
    expect(document.body.textContent).not.toMatch(/test call/i);
  });
  it("a list that could not be read says so; the page still has its header", () => {
    render(<CallsV6 {...props({ calls: null })} />);
    expect(screen.getByRole("alert")).toHaveTextContent("The calls could not be read just now.");
    expect(screen.getByRole("heading", { level: 1, name: "Calls" })).toBeInTheDocument();
  });
  it("the call in the address is open under its row, the list stays around it", () => {
    render(<CallsV6 {...props({ selectedId: id(2), selected: { call: DETAIL, timeline: TL }, teach: teach(), approve: async () => ({ ok: true as const, message: "ok" }) })} />);
    expect(document.querySelector('[data-part="call-panel"]')).toHaveTextContent("Lakshmi");
    expect(document.querySelectorAll('[data-part="calls-table"] tbody tr[data-call]')).toHaveLength(5);
    expect(document.querySelector(`[data-call="${id(2)}"]`)?.nextElementSibling).toContainElement(document.querySelector('[data-part="call-panel"]'));
    expect(document.querySelectorAll('[data-part="call-panel"]')).toHaveLength(1);
  });
  it("a call from a link that the list does not hold (older, or left out by the filters) gets its own row on top", () => {
    render(<CallsV6 {...props({ query: parseCallsQuery({ status: "no_answer" }), selectedId: id(2), selected: { call: DETAIL, timeline: TL } })} />);
    const rows = [...document.querySelectorAll('[data-part="calls-table"] tbody tr[data-call]')].map((e) => e.getAttribute("data-call"));
    expect(rows).toEqual([id(2), id(3)]);
    expect(screen.getByRole("button", { name: "Lakshmi" })).toHaveAttribute("aria-expanded", "true");
  });
  it("'Other calls from this person' only by the same saved customer, never by an equal name", () => {
    const calls = [row(2), row(6, { created_at: "2026-11-10T05:00:00Z" }), row(7, { lead_id: null }), row(8, { lead_id: Q })];
    render(<CallsV6 {...props({ calls, selectedId: id(2), selected: { call: DETAIL, timeline: TL } })} />);
    const links = within(document.querySelector('[data-part="call-others"]') as HTMLElement).getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual([`${BASE}/calls/${id(6)}`]);
    cleanup();
    render(<CallsV6 {...props({ calls: calls.slice(2), selectedId: id(2), selected: { call: DETAIL, timeline: TL } })} />);
    expect(document.querySelector('[data-part="call-others"]')).toBeNull();
  });
  it("an open call that cannot be read says so and can be closed", () => {
    render(<CallsV6 {...props({ selectedId: id(2), selected: { call: null, timeline: null } })} />);
    expect(document.querySelector('[data-part="call-panel-missing"]')).toHaveTextContent("This call could not be read right now.");
    nav.push.mockReset();
    fireEvent.click(within(document.querySelector('[data-part="call-panel-missing"]') as HTMLElement).getByRole("button", { name: "Close" }));
    expect(nav.push).toHaveBeenCalledWith(`${BASE}/calls`, { scroll: false });
  });
  it("'Older' follows the API's cursor", () => {
    render(<CallsV6 {...props({ olderHref: `${BASE}/calls?cursor=2026-11-01T00%3A00%3A00Z` })} />);
    expect(screen.getByRole("link", { name: "Older calls" })).toHaveAttribute("href", `${BASE}/calls?cursor=2026-11-01T00%3A00%3A00Z`);
  });
  it("shows only 20 rows first when there are 50 calls, and 'Show more' reveals 20 more at a time", () => {
    const fifty = Array.from({ length: 50 }, (_, i) => row(i + 1, { who: `Caller ${i + 1}` }));
    render(<CallsV6 {...props({ calls: fifty })} />);
    expect(document.querySelectorAll('[data-part="calls-table"] tbody tr')).toHaveLength(20);
    const btn = () => document.querySelector('[data-part="calls-show-more"]') as HTMLButtonElement | null;
    expect(btn()).toHaveTextContent("Show more (30)");
    fireEvent.click(btn()!);
    expect(document.querySelectorAll('[data-part="calls-table"] tbody tr')).toHaveLength(40);
    expect(btn()).toHaveTextContent("Show more (10)");
    fireEvent.click(btn()!);
    expect(document.querySelectorAll('[data-part="calls-table"] tbody tr')).toHaveLength(50);
    expect(btn()).toBeNull();
  });
  it("shows no phone number or wa.me link anywhere in the markup it builds", () => {
    render(<CallsV6 {...props({ selectedId: id(2), selected: { call: DETAIL, timeline: TL } })} />);
    expect(document.body.innerHTML).not.toMatch(/wa\.me|href="tel:/);
  });
});

describe("callsHref", () => {
  it("keeps a call and the query together", () => {
    expect(callsHref(BASE, parseCallsQuery({ status: "spam" }), id(1))).toBe(`${BASE}/calls/${id(1)}?status=spam`);
  });
  it("keeps the tab (`?bucket=`) and leaves out All; a word that is not a tab is All", () => {
    expect(callsHref(BASE, parseCallsQuery({ bucket: "missed", when: "7d" }))).toBe(`${BASE}/calls?when=7d&bucket=missed`);
    expect(callsHref(BASE, parseCallsQuery({ bucket: "all" }))).toBe(`${BASE}/calls`);
    expect(parseCallsQuery({ bucket: "../x" }).bucket).toBe("all");
    expect(parseCallsQuery({ bucket: ["test", "other"] }).bucket).toBe("test");
  });
});

describe("the Calls tabs (IA step 2)", () => {
  const COUNTS = { buckets: { all: 8, incoming: 2, outgoing: 6, missed: 1, test: 1, other: 2 }, statuses: { completed: 4, asked_person: 0, cut_short: 0, transferred: 0, no_answer: 4, rejected: 0, spam: 0, live: 0 } };
  const props = (over: Partial<React.ComponentProps<typeof CallsV6>> = {}): React.ComponentProps<typeof CallsV6> => ({
    words: W, lang: "en", base: BASE, query: parseCallsQuery({}), calls: ROWS, now: NOW, olderHref: null, selectedId: null, shortWhen: when, selected: null, when, language: "Telugu", canRead: true, teach: null, approve: null, liveControls: null,
    help: <i data-help />, testHref: null, repoll: null, counts: COUNTS, ...over,
  });
  it("five real links with the counts from the API, the open one marked; no 'Other' tab (owner's walkthrough, 23 Dec)", () => {
    render(<CallsV6 {...props({ query: parseCallsQuery({ bucket: "missed" }) })} />);
    const nav = screen.getByRole("navigation", { name: "Kinds of calls" });
    const tabs = within(nav).getAllByRole("link");
    expect(tabs.map((a) => a.textContent)).toEqual(["All8", "Incoming2", "Outgoing6", "Missed1", "Test1"]);
    expect(within(nav).getByRole("link", { name: /Missed/ })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: /Missed/ })).toHaveAttribute("href", `${BASE}/calls?bucket=missed`);
    expect(within(nav).getByRole("link", { name: /^All/ })).toHaveAttribute("href", `${BASE}/calls`);
    expect(within(nav).getByRole("link", { name: /Test/ })).not.toHaveAttribute("aria-current");
  });
  it("a tab keeps the date and the search that were chosen", () => {
    render(<CallsV6 {...props({ query: parseCallsQuery({ when: "7d", q: "sita" }) })} />);
    expect(screen.getByRole("link", { name: /Outgoing/ })).toHaveAttribute("href", `${BASE}/calls?when=7d&q=sita&bucket=outgoing`);
  });
  it("without counts (the API answered 404) there are no tabs and the old list is whole", () => {
    render(<CallsV6 {...props({ counts: null })} />);
    expect(document.querySelector('[data-part="calls-tabs"]')).toBeNull();
    expect(document.querySelectorAll('[data-part="calls-table"] tbody tr')).toHaveLength(5);
  });
  it("shows the calling rules once: the panel's own block when there is one, else the folded one (it was drawn twice, seen in a real browser)", () => {
    const { container, rerender } = render(<CallsV6 {...props()} />);
    expect(container.querySelectorAll('[data-part="calling-rules"]')).toHaveLength(1);
    rerender(<CallsV6 {...props({ top: <section data-part="calling-rules">panel</section> })} />);
    expect(container.querySelectorAll('[data-part="calling-rules"]')).toHaveLength(1);
    expect(container.querySelector('[data-part="calling-rules"]')).toHaveTextContent("panel");
  });
  it("a tab with no calls says no calls match (not 'make a test call') and offers to clear", () => {
    render(<CallsV6 {...props({ calls: [], query: parseCallsQuery({ bucket: "test" }), counts: { ...COUNTS, buckets: { ...COUNTS.buckets, test: 0 } } })} />);
    expect(document.querySelector('[data-part="calls-none"]')).toHaveTextContent("No calls match");
    expect(screen.getByRole("link", { name: "Clear filters" })).toHaveAttribute("href", `${BASE}/calls`);
    expect(document.querySelector('[data-part="calls-tabs"]')).not.toBeNull();
  });
});

void waitFor;

describe("Calls as a list (CALLS_OPEN)", () => {
  it("one hairline row per call: who, a sentence, when; no column headings, no cost column", () => {
    vi.stubEnv("CALLS_OPEN", "1");
    const { container } = render(<CallsTable words={W} base={BASE} query={parseCallsQuery({})} items={ROWS} selectedId={null} when={when} />);
    vi.unstubAllEnvs();
    expect(container.querySelector("table")).toBeNull();
    expect(container.querySelectorAll("li[data-call]")).toHaveLength(ROWS.length);
    expect(screen.queryByText("Cost")).toBeNull();
    expect(container.querySelector("[data-open]")).not.toBeNull();
  });
});

describe("honest counts on the status chips (review, 25 Dec 2026)", () => {
  const COUNTS = { buckets: { all: 71, incoming: 40, outgoing: 31, missed: 5, test: 1, other: 0 }, statuses: { completed: 50, asked_person: 0, cut_short: 0, transferred: 2, no_answer: 15, rejected: 4, spam: 0, live: 0 } };
  const props = (over: Partial<React.ComponentProps<typeof CallsV6>> = {}): React.ComponentProps<typeof CallsV6> => ({
    words: W, lang: "en", base: BASE, query: parseCallsQuery({}), calls: ROWS, now: NOW, olderHref: null, selectedId: null, shortWhen: when, selected: null, when, language: "Telugu", canRead: true, teach: null, approve: null, liveControls: null, help: <i data-help />, testHref: null, repoll: null, counts: COUNTS, ...over,
  } as React.ComponentProps<typeof CallsV6>);
  const chipText = (s: string) => document.querySelector(`[data-chip="${s}"]`)?.textContent ?? "";
  it("nothing narrows the list: the workspace's own numbers from the API (71, 50 completed), not the rows on the page", () => {
    render(<CallsV6 {...props({ olderHref: `${BASE}/calls?cursor=x`, partial: true })} />);
    expect(chipText("all")).toMatch(/71$/);
    expect(chipText("completed")).toMatch(/50$/);
  });
  it("a date narrows it and more calls follow: no numbers on the chips", () => {
    render(<CallsV6 {...props({ query: parseCallsQuery({ when: "7d" }), olderHref: `${BASE}/calls?cursor=x`, partial: true })} />);
    expect(chipText("all")).toBe("All");
    expect(document.querySelector('[data-chip="completed"] b')).toBeNull();
  });
  it("the page holds every call and a date narrows it: the numbers of the rows shown", () => {
    render(<CallsV6 {...props({ query: parseCallsQuery({ when: "7d" }) })} />);
    expect(document.querySelector('[data-chip="all"] b')).not.toBeNull();
  });
});
