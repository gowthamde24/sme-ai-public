import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
vi.mock("./LazyRefusalButtons", async () => ({ RefusalButtons: (await import("./RefusalButtons")).RefusalButtons }));
vi.mock("../visits/LazySlotPicker", async () => ({ SlotPicker: (await import("../visits/SlotPicker")).SlotPicker }));

import { wordsFor } from "@/i18n/app-words";
import { parseRefusalCheck } from "@/lib/api/calls";

import { RefusalCheck } from "../calls/v6/RefusalCheck";
import { NeedsYou } from "./NeedsYou";
import { NeedsProvider } from "./needs-store";
import { NOW, U, WORDS, classic, fakeActions } from "./today-test-kit";

// C1's docs/contracts/refusal-to-check.md: kind refusal_to_check, id = the CALL's, target {phone_call}, Owner and Admin only, no number and no Call button
const CALL = "55555555-5555-4555-8555-555555555552";
const item = () => classic({ kind: "refusal_to_check", id: CALL, customer: "Ravi", city: null, agent: "followup_desk", summary: "Perhaps they asked not to be called.", amount_paise: null, target: { type: "phone_call", id: CALL }, href: `/app/tenants/${U}/calls/${CALL}` } as never);
const show = (actions = fakeActions(), role: "owner" | "admin" | "sales" = "owner") =>
  render(
    <NeedsProvider initial={[{ ...item(), key: `refusal_to_check-${CALL}` }]} waiting={1}>
      <NeedsYou words={WORDS} role={role} actions={actions} now={NOW} lang="en" design />
    </NeedsProvider>,
  );
afterEach(cleanup);

describe("Did they ask not to be called? on Today (C1 refusal_to_check)", () => {
  it("says READ that part of the call (no recording, no listen, no follow-up), with 'Read the call' and two answers; no Call, no Done", () => {
    show();
    const row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(row).toHaveTextContent("Read that part of the call");
    expect(row).not.toHaveTextContent(/listen|follow up/i);
    expect(within(row).getByRole("link", { name: "Read the call" })).toHaveAttribute("href", `/app/tenants/${U}/calls/${CALL}`);
    expect(within(row).getByRole("button", { name: "They asked not to be called" })).toBeInTheDocument();
    expect(within(row).getByRole("button", { name: "No, calls are fine" })).toBeInTheDocument();
    expect(within(row).queryByRole("button", { name: /^(Call|Done)/ })).toBeNull();
  });
  it("'No, calls are fine' answers at once with fine; 'They asked not to be called' asks once more (it cannot be taken back) and only then sends asked", async () => {
    const refusalAnswer = vi.fn(async () => ({ ok: true as const, message: "Done." }));
    show(fakeActions({ refusalAnswer }));
    const row = () => document.querySelector("[data-needs-row]") as HTMLElement;
    fireEvent.click(within(row()).getByRole("button", { name: "They asked not to be called" }));
    expect(refusalAnswer).not.toHaveBeenCalled();
    expect(row()).toHaveTextContent("We will never call or message them automatically again. This cannot be undone.");
    fireEvent.click(within(row()).getByRole("button", { name: "Go back" }));
    expect(within(row()).getByRole("button", { name: "No, calls are fine" })).toBeInTheDocument();
    fireEvent.click(within(row()).getByRole("button", { name: "No, calls are fine" }));
    await vi.waitFor(() => expect(refusalAnswer).toHaveBeenCalledWith(CALL, "fine"));
    cleanup();
    refusalAnswer.mockClear();
    show(fakeActions({ refusalAnswer }));
    fireEvent.click(within(row()).getByRole("button", { name: "They asked not to be called" }));
    fireEvent.click(within(row()).getByRole("button", { name: "Yes, they asked not to be called" }));
    await vi.waitFor(() => expect(refusalAnswer).toHaveBeenCalledWith(CALL, "asked"));
  });
  it("a screen that cannot answer (no action: Sales, an older bind) offers no answer buttons", () => {
    show({ ...fakeActions(), refusalAnswer: undefined } as unknown as ReturnType<typeof fakeActions>);
    const row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(within(row).queryByRole("button", { name: /asked not to be called|calls are fine/ })).toBeNull();
  });
});

describe("Did they ask not to be called? on the call's page", () => {
  const W = wordsFor("en", ["calls6.refusal."]);
  const check = (over = {}) => ({ state: "open" as const, line: 12, holdsCalls: true, callsNow: null, people: [] as string[], canAnswer: true, answeredAt: null, ...over });
  it("reads the API's field; anything else is nothing", () => {
    expect(parseRefusalCheck({ state: "open", line: 12, holds_calls: true, can_answer: true, answered_at: null })).toEqual({ state: "open", line: 12, holdsCalls: true, callsNow: null, people: [], canAnswer: true, answeredAt: null });
    expect(parseRefusalCheck({ state: "weird" })).toBeNull();
    expect(parseRefusalCheck(null)).toBeNull();
    expect(parseRefusalCheck({ state: "fine", line: -1 })?.line).toBeNull();
  });
  it("open: the question with the same two answers; the marked line is named; 'asked' asks once more, then says what happens (on the list)", async () => {
    const answer = vi.fn(async () => ({ ok: true as const, answer: "asked" as const, onDoNotCall: true }));
    render(<RefusalCheck words={W} check={check()} answer={answer} />);
    expect(screen.getByText(/Read the marked line below/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "They asked not to be called" }));
    expect(screen.getByText("We will never call or message them automatically again. This cannot be undone.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Yes, they asked not to be called" }));
    await vi.waitFor(() => expect(answer).toHaveBeenCalledWith("asked"));
    expect(await screen.findByText(/on the do-not-call list: no automatic call, no WhatsApp/)).toBeInTheDocument();
  });
  it("with no number any more it says nothing was added; Sales sees the state and no buttons; fine leaves the small 'They asked' button; asked is only the fact", async () => {
    const answer = vi.fn(async () => ({ ok: true as const, answer: "asked" as const, onDoNotCall: false }));
    render(<RefusalCheck words={W} check={check({ line: null })} answer={answer} />);
    expect(screen.getByText(/Read the call below/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "They asked not to be called" }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, they asked not to be called" }));
    expect(await screen.findByText("We no longer have their number, so nothing was added to the list.")).toBeInTheDocument();
    cleanup();
    render(<RefusalCheck words={W} check={check({ canAnswer: false })} answer={null} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("Only the Owner or an Admin can answer this.")).toBeInTheDocument();
    cleanup();
    render(<RefusalCheck words={W} check={check({ state: "fine" })} answer={answer} />);
    expect(screen.getByRole("button", { name: "They asked not to be called" })).toBeInTheDocument();
    cleanup();
    render(<RefusalCheck words={W} check={check({ state: "asked" })} answer={answer} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText(/They are on the do-not-call list/)).toBeInTheDocument();
  });
  it("Sales do not read a transcript: the open question says the Owner or an Admin reads and answers, not 'Read the marked line'", () => {
    render(<RefusalCheck words={W} check={check({ canAnswer: false })} answer={null} />);
    expect(screen.queryByText(/Read the marked line/)).toBeNull();
    expect(screen.getByText(/The Owner or an Admin reads the call and answers/)).toBeInTheDocument();
  });
  it("asked without a held number does not claim the do-not-call list; fine does not promise 'as usual'", () => {
    render(<RefusalCheck words={W} check={check({ state: "asked", holdsCalls: false })} answer={null} />);
    expect(screen.getByText("They asked not to be called.")).toBeInTheDocument();
    expect(screen.queryByText(/do-not-call list/)).toBeNull();
    expect(W["calls6.refusal.done.fine"]).not.toMatch(/as usual/);
  });
  it("says what calls_now says, not the answer alone (28 Dec): fine on a listed number still says we do not call; asked with no number says nothing was added", async () => {
    const check = (over = {}) => ({ state: "open" as const, line: 1, holdsCalls: true, callsNow: "held" as const, people: [] as string[], canAnswer: true, answeredAt: null, ...over });
    const answer = vi.fn(async () => ({ ok: true as const, answer: "fine" as const, onDoNotCall: true, callsNow: "listed" as const }));
    render(<RefusalCheck words={W} check={check()} answer={answer} />);
    expect(screen.getByText("We do not call them automatically until this is answered.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "No, calls are fine" }));
    expect(await screen.findByText(/on the do-not-call list all the same: we still do not call them/)).toBeInTheDocument();
    cleanup();
    const none = vi.fn(async () => ({ ok: true as const, answer: "asked" as const, onDoNotCall: false, callsNow: "no_number" as const }));
    render(<RefusalCheck words={W} check={check()} answer={none} />);
    fireEvent.click(screen.getByRole("button", { name: "They asked not to be called" }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, they asked not to be called" }));
    expect(await screen.findByText("We no longer have their number, so nothing was added to the list.")).toBeInTheDocument();
    cleanup();
    render(<RefusalCheck words={W} check={check({ state: "fine", callsNow: "held" })} answer={null} />);
    expect(screen.getByText(/Another call of theirs has the same question/)).toBeInTheDocument();
    cleanup();
    render(<RefusalCheck words={W} check={check({ state: "fine", callsNow: "free" })} answer={null} />);
    expect(screen.getByText("We may call them again.")).toBeInTheDocument();
  });
  it("an API without calls_now: the page behaves as before", () => {
    expect(parseRefusalCheck({ state: "open", line: 1, holds_calls: true, can_answer: true })?.callsNow).toBeNull();
    expect(parseRefusalCheck({ state: "open", calls_now: "held" })?.callsNow).toBe("held");
    expect(parseRefusalCheck({ state: "open", calls_now: "weird" })?.callsNow).toBeNull();
  });
  it("names every person an answer is about, beside the buttons and in the second question; no_consent says we still do not call", () => {
    render(<RefusalCheck words={W} check={check({ people: ["Lakshmi", "Ravi"] })} answer={vi.fn()} />);
    expect(screen.getByText("This is about: Lakshmi, Ravi.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "They asked not to be called" }));
    expect(screen.getByText(/This puts all of them on the list: Lakshmi, Ravi/)).toBeInTheDocument();
    cleanup();
    render(<RefusalCheck words={W} check={check({ state: "fine", callsNow: "no_consent" })} answer={null} />);
    expect(screen.getByText(/we still do not call them automatically: there is no permission to call saved/)).toBeInTheDocument();
    expect(parseRefusalCheck({ state: "open", calls_now: "no_consent", people: ["A", 3, "B"] })).toMatchObject({ callsNow: "no_consent", people: ["A", "B"] });
  });
});
