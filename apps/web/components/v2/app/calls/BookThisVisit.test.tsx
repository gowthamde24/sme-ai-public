import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
// the lazy form (a chunk of its own) is the real one in a test
vi.mock("./LazyBookFromCall", async () => ({ BookFromCallForm: (await import("./BookFromCall")).BookFromCallForm }));

import { slotsJson } from "@/lib/api/visits-fixtures";
import type { VisitAsked } from "@/lib/calls/visit-asked";
import type { BookFromCall } from "./book-from-call-types";

import { WORDS } from "../today/today-test-kit";
import { startChoice } from "./BookFromCall";
import { BookThisVisit } from "./BookThisVisit";

/** "Book this visit" on a call (C1, 22 Dec 2026): the reason, the button, the form (the caller's clear time preselected, else picked) and what the press answers. */
const C = "33333333-3333-4333-8333-333333333333";
const NOW = Date.parse("2026-12-22T05:00:00Z"); // 22 Dec, 10:30 in India
const BASE = "/app/tenants/T";
const asked = (over: Partial<VisitAsked> = {}): VisitAsked => ({ at: null, dayText: null, timeText: null, bookable: true, reason: null, ...over });
const okBook = () => vi.fn(async () => ({ ok: true as const, message: "Visit booked: Sat, 27 Dec, 11:00", existing: null as string | null }));
const slots = vi.fn(async (date: string) => ({ ok: true as const, slots: slotsJson(date) }));
const draw = (o: { a?: VisitAsked | null; name?: string | null; book?: BookFromCall | null; onBooked?: (m: string) => void } = {}) =>
  render(<BookThisVisit words={WORDS} lang="en" base={BASE} callId={C} asked={o.a === undefined ? asked() : o.a} name={o.name ?? null} book={o.book === undefined ? okBook() : o.book} slots={slots} now={NOW} onBooked={o.onBooked} />);
const press = async (name: string | RegExp) => act(async () => void fireEvent.click(screen.getByRole("button", { name })));

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("the button", () => {
  it("an older API (no visit_asked) or no visit asked: nothing is drawn", () => {
    const { container } = render(<BookThisVisit words={WORDS} lang="en" base={BASE} callId={C} asked={undefined} name={null} book={okBook()} slots={slots} now={NOW} />);
    expect(container).toBeEmptyDOMElement();
    cleanup();
    expect(draw({ a: null }).container).toBeEmptyDOMElement();
  });
  it("Owner, Admin, Sales (the action is given): the button; a role without it: no button", () => {
    draw();
    expect(screen.getByRole("button", { name: "Book this visit" })).toBeInTheDocument();
    cleanup();
    draw({ book: null });
    expect(screen.queryByRole("button", { name: "Book this visit" })).toBeNull();
  });
  it.each([
    ["test_call", "This was a test call, so there is no visit to book."],
    ["no_number", "The caller's number was not kept. Book the visit in Visits."],
    ["do_not_call", "This number is on your do-not-contact list, so the visit cannot be booked here."],
    ["already_booked", "A visit is already booked from this call."],
    ["visit_cancelled", "This visit was cancelled. Book again in Visits."],
  ] as const)("not bookable (%s): the reason in one line, no button", (reason, line) => {
    draw({ a: asked({ bookable: false, reason }) });
    expect(screen.getByText(line)).toHaveAttribute("data-reason", reason);
    expect(screen.queryByRole("button")).toBeNull();
  });
  it("not bookable with no reason (a live call): nothing", () => {
    expect(draw({ a: asked({ bookable: false }) }).container).toBeEmptyDOMElement();
  });
});

describe("the form", () => {
  it("a clear time: that day and slot are preselected, the person still presses Book visit; nothing is sent to the customer is never claimed otherwise", async () => {
    const book = okBook();
    draw({ a: asked({ at: "2026-12-27T05:30:00Z", dayText: "Saturday", timeText: "11 o'clock" }), name: "Lakshmi", book });
    await press("Book this visit");
    expect(screen.getByText("Booking also saves this caller as a customer.")).toBeInTheDocument();
    expect(screen.getByText("The caller said: Saturday, 11 o'clock")).toBeInTheDocument();
    expect(screen.getByText("The time the caller agreed is picked. Check it, then book.")).toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toHaveValue("Lakshmi");
    expect(screen.getByLabelText("Day")).toHaveValue("2026-12-27");
    expect(await screen.findByRole("button", { name: /^11 am/ })).toHaveAttribute("aria-pressed", "true");
    expect(book).not.toHaveBeenCalled();
    await press("Book visit");
    expect(book).toHaveBeenCalledWith({ callId: C, date: "2026-12-27", slot: "11:00", name: "Lakshmi" });
    expect(document.body.textContent).not.toMatch(/sent|WhatsApp|message/i);
  });
  it("no clear time: today, no slot; Book visit waits until a free time is picked (never a guess)", async () => {
    const book = okBook();
    draw({ a: asked({ dayText: "this weekend" }), book });
    await press("Book this visit");
    expect(screen.getByLabelText("Name")).toHaveValue("");
    expect(screen.getByLabelText("Name")).toHaveAttribute("placeholder", "Name (optional)");
    expect(screen.getByLabelText("Day")).toHaveValue("2026-12-22");
    expect(screen.queryByText(/The time the caller agreed/)).toBeNull();
    expect(screen.getByRole("button", { name: "Book visit" })).toBeDisabled();
    await screen.findByRole("button", { name: /^10 am/ });
    fireEvent.change(screen.getByLabelText("Day"), { target: { value: "2026-12-28" } });
    const later = await screen.findByRole("button", { name: /^3:30 pm/ });
    await act(async () => void fireEvent.click(later));
    expect(slots).toHaveBeenCalledWith("2026-12-28");
    await press("Book visit");
    expect(book).toHaveBeenCalledWith({ callId: C, date: "2026-12-28", slot: "15:30", name: "" });
  });
  it("the agreed time is full, or not a time of that day: one sentence says so, nothing is picked, and it can be booked only after another choice (owner, 27 Dec 2026)", async () => {
    const day = (date: string) => ({ ok: true as const, slots: { ...slotsJson(date), slots: slotsJson(date).slots.map((x) => (x.start === "11:00" ? { ...x, free: 0 } : { ...x, free: 1 })) } });
    for (const [at, line] of [["2026-12-28T05:30:00Z", "11 am is full. Pick another time."], ["2026-12-28T00:30:00Z", "6 am is not a visit time on this day. Pick another time."]] as const) {
      const book = okBook();
      slots.mockImplementationOnce(async (date: string) => day(date));
      draw({ a: asked({ at }), book });
      await press("Book this visit");
      expect(await screen.findByText(line)).toBeInTheDocument();
      expect(document.querySelectorAll('[aria-pressed="true"]')).toHaveLength(0);
      expect(screen.queryByText(/The time the caller agreed/)).toBeNull();
      expect(screen.getByRole("button", { name: "Book visit" })).toBeDisabled();
      await press(/^12 pm/);
      expect(screen.queryByText(line)).toBeNull();
      await press("Book visit");
      expect(book).toHaveBeenCalledWith({ callId: C, date: "2026-12-28", slot: "12:00", name: "" });
      cleanup();
    }
  });
  it("a booking: the day and time, 'Already a customer', Open visits; the page is read again and Today is told", async () => {
    const onBooked = vi.fn();
    const book = vi.fn(async () => ({ ok: true as const, message: "Visit booked: Sat, 27 Dec, 11:00", existing: "Already a customer: Lakshmi Devi" }));
    draw({ a: asked({ at: "2026-12-27T05:30:00Z" }), book, onBooked });
    await press("Book this visit");
    await screen.findByRole("button", { name: /^11 am/ });
    await press("Book visit");
    expect(screen.getByRole("status")).toHaveTextContent("Visit booked: Sat, 27 Dec, 11:00");
    expect(screen.getByText("Already a customer: Lakshmi Devi")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open visits" })).toHaveAttribute("href", `${BASE}/visits`);
    expect(refresh).toHaveBeenCalled();
    expect(onBooked).toHaveBeenCalledWith("Visit booked: Sat, 27 Dec, 11:00 Already a customer: Lakshmi Devi");
  });
  it("a refusal: its sentence, the form stays; a stale one reads the page again", async () => {
    const book = vi.fn(async () => ({ ok: false as const, error: "Every place at that time is taken. Choose another time.", stale: true }));
    draw({ a: asked({ at: "2026-12-27T05:30:00Z" }), book });
    await press("Book this visit");
    await screen.findByRole("button", { name: /^11 am/ });
    await press("Book visit");
    expect(screen.getByRole("alert")).toHaveTextContent("Every place at that time is taken.");
    expect(screen.getByRole("button", { name: "Book visit" })).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();
  });
  it("an action that throws says the general sentence; Not now closes the form", async () => {
    draw({ a: asked({ at: "2026-12-27T05:30:00Z" }), book: vi.fn(async () => { throw new Error("x"); }) });
    await press("Book this visit");
    await screen.findByRole("button", { name: /^11 am/ });
    await press("Book visit");
    expect(screen.getByRole("alert")).toHaveTextContent("That did not work.");
    await press("Not now");
    expect(screen.getByRole("button", { name: "Book this visit" })).toBeInTheDocument();
  });
  it("startChoice: the India day and clock of the clear time, else today with no slot", () => {
    expect(startChoice(asked({ at: "2026-12-27T03:30:00Z" }), NOW)).toEqual({ date: "2026-12-27", slot: "09:00" });
    expect(startChoice(asked(), NOW)).toEqual({ date: "2026-12-22", slot: null });
  });
});

describe("the WhatsApp confirmation beside the button (25 Dec 2026)", () => {
  const at = "2026-12-27T05:30:00Z";
  const withBox = async (answer: object) => {
    const book = okBook();
    const confirmation = vi.fn(async () => answer as never);
    render(<BookThisVisit words={WORDS} lang="en" base={BASE} callId={C} asked={asked({ at })} name={null} book={book} slots={slots} confirmation={confirmation} now={NOW} />);
    await press("Book this visit");
    return { book, confirmation };
  };
  it("shown and ticked: the person sees it before saving and may untick it", async () => {
    const { book, confirmation } = await withBox({ state: "known", willSend: true, reason: null, ticked: true, when: "now" });
    expect(confirmation).toHaveBeenCalledWith(C);
    fireEvent.click(screen.getByLabelText("Send the customer a confirmation on WhatsApp"));
    await press("Book visit");
    expect(book).toHaveBeenCalledWith({ callId: C, date: "2026-12-27", slot: "11:00", name: "", sendConfirmation: false });
  });
  it.each([
    [{ state: "off" }, null],
    [{ state: "known", willSend: false, reason: "no_permission", ticked: true, when: null }, "No WhatsApp message will go out. The customer has not agreed to WhatsApp messages."],
  ])("off, or none can go: no box and the booking of before", async (answer, line) => {
    const { book } = await withBox(answer);
    expect(screen.queryByLabelText(/confirmation on WhatsApp/)).toBeNull();
    if (line) expect(screen.getByText(line)).toBeInTheDocument();
    else expect(screen.queryByText(/WhatsApp/)).toBeNull();
    await press("Book visit");
    expect(book).toHaveBeenCalledWith({ callId: C, date: "2026-12-27", slot: "11:00", name: "" });
  });
});
