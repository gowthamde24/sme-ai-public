import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import app from "@/i18n/strings/app.json";

const push = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }) }));

import { MessageConfirm } from "./MessageConfirm";
import { MessageResult } from "./MessageResult";
import { NAME_CHECK_WAIT_MS, NameCheckDone } from "./name-check";

/** The REAL words of the app (every msf., msg., camp. and today.err. word, English): a word a screen needs that is not among them would show as a raw key, so these tests never add a word of their own. */
const dict = app as unknown as Record<string, Record<string, string>>;
const WORDS: Record<string, string> = { ...Object.fromEntries(Object.entries(dict).filter(([k]) => /^(msf\.|msg\.|camp\.|today\.err\.)/.test(k)).map(([k, v]) => [k, v.en])), "vi.lang.code": "en" };
const SAVED = [{ day: "2027-01-02", time: "10:00", past: false }, { day: "2027-01-04", time: "09:00", past: false }];
const draw = (over: Partial<React.ComponentProps<typeof MessageConfirm>> = {}) =>
  render(<MessageConfirm base="/app/tenants/t1" words={WORDS} campaignId="c1" kind="exam" lang="en" parents={31} bodies={["Hello, Term 2 exams start on 5 January. – Vidya Public School"]} saved={SAVED} today="2026-12-31" times={["10 am"]} sha={"a".repeat(64)} issues={[]} demo={false} toClass="" realOff={false} sendingOn canSend approve={vi.fn(async () => ({ ok: true as const }))} {...over} />);
afterEach(() => { cleanup(); push.mockClear(); refresh.mockClear(); sessionStorage.clear(); });

describe("the page before a message goes", () => {
  it("says how many parents, the SAVED times (never worked out again), the message as they read it, and sends once", async () => {
    const approve = vi.fn(async () => ({ ok: true as const }));
    draw({ approve });
    expect(screen.getByText("31 parents get this message.")).toBeInTheDocument();
    expect(document.querySelector("[data-part=when]")).toHaveTextContent("Goes on 2 January 2027 at 10 am. and once more on 4 January 2027 at 9 am.");
    expect(document.querySelector("[data-part=msg-bubble]")).toHaveTextContent("Term 2 exams start on 5 January");
    fireEvent.click(screen.getByRole("button", { name: "Send to 31 parents" }));
    await waitFor(() => expect(approve).toHaveBeenCalledWith("c1", "a".repeat(64)));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app/tenants/t1/announcements/c1"));
  });
  it("a time that has gone by is not shown as the first: the next one is; when none is left it says so and the button waits (nothing is silently skipped)", () => {
    draw({ saved: [{ day: "2026-12-31", time: "10:00", past: true }, { day: "2027-01-04", time: "09:00", past: false }] });
    expect(document.querySelector("[data-part=when]")).toHaveTextContent("Goes on 4 January 2027 at 9 am.");
    cleanup();
    draw({ saved: [{ day: "2026-12-31", time: "10:00", past: true }, { day: "2027-01-01", time: "09:00", past: true }] });
    expect(document.querySelector("[data-part=when]")).toHaveTextContent("The time for this message has gone by");
    expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeDisabled();
    expect(screen.getByRole("link", { name: "Change" })).toBeInTheDocument();
  });
  it("today and tomorrow are said as words; the number of messages already past comes back from the approval and is sent on to the result page", async () => {
    draw({ saved: [{ day: "2026-12-31", time: "15:00", past: false }] });
    expect(document.querySelector("[data-part=when]")).toHaveTextContent("Goes today at 3 pm.");
    cleanup();
    draw({ saved: [{ day: "2027-01-01", time: "09:00", past: false }] });
    expect(document.querySelector("[data-part=when]")).toHaveTextContent("Goes tomorrow at 9 am");
    cleanup();
    draw({ approve: vi.fn(async () => ({ ok: true as const, past: 1 })) });
    fireEvent.click(screen.getByRole("button", { name: "Send to 31 parents" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app/tenants/t1/announcements/c1?past=1"));
  });
  it("a demo business says 'Try it, nothing is really sent'; a real business whose sending is off is told so", () => {
    draw({ demo: true, sendingOn: false });
    expect(screen.getByRole("button", { name: "Try it, nothing is really sent" })).toBeInTheDocument();
    expect(document.querySelector("[data-part=sending-off]")).toBeNull();
    cleanup();
    draw({ sendingOn: false });
    expect(document.querySelector("[data-part=sending-off]")).toHaveTextContent(WORDS["camp.ap.switchoff.now"]);
  });
  it("what stands in the way is said and the button waits; nobody to reach says so; a refusal for the second code links to Security", async () => {
    draw({ issues: ["The message has no approved WhatsApp template yet."] });
    expect(screen.getByRole("alert")).toHaveTextContent("The message has no approved WhatsApp template yet.");
    expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeDisabled();
    cleanup();
    draw({ parents: 0 });
    expect(screen.getByText(WORDS["msf.c.none"])).toBeInTheDocument();
    cleanup();
    draw({ approve: vi.fn(async () => ({ ok: false as const, error: "Sign in again with your second code.", mfa: true })) });
    fireEvent.click(screen.getByRole("button", { name: "Send to 31 parents" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("second code");
    expect(alert.querySelector("a")).toHaveAttribute("href", "/app/security");
    expect(push).not.toHaveBeenCalled();
  });
  it("only the Owner sends; others read it. Change goes back to the same draft's form with the answers kept", () => {
    draw({ canSend: false });
    expect(screen.queryByRole("button", { name: /Send to/ })).toBeNull();
    expect(screen.getByText(/^Only the Owner sends\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Change" })).toHaveAttribute("href", "/app/tenants/t1/announcements/new?kind=exam&from=c1");
  });
  it("says to whom: the class read from what was SAVED (not from this browser), else the whole school; a fee reminder says who is on the list and why", async () => {
    sessionStorage.setItem("msg:c1", JSON.stringify({ skipped: 2 }));
    draw({ toClass: "Class 5 A" });
    await waitFor(() => expect(document.querySelector("[data-part=to]")).toHaveTextContent("To: Class 5 A"));
    expect(document.querySelector("[data-part=skipped]")).toHaveTextContent("2 parents have no number");
    cleanup();
    sessionStorage.clear();
    draw();
    expect(document.querySelector("[data-part=to]")).toHaveTextContent("To: The whole school");
    cleanup();
    draw({ kind: "fee_due", saved: [], times: ["9 am", "10 am"] });
    expect(document.querySelector("[data-part=to]")).toHaveTextContent("To: The parents who still owe a fee");
    expect(document.querySelector("[data-part=when]")).toHaveTextContent("Goes on each parent's own due day at 10 am. and once more the day before, at 9 am.");
    expect(document.querySelector("[data-part=fee-note]")).toHaveTextContent("already past the due day is not");
    expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeEnabled();
  });
  it("the first time has gone by but the reminder has not: said BEFORE the press, with both days; a child's name and a real business are said too", () => {
    draw({ saved: [{ day: "2026-12-31", time: "10:00", past: true }, { day: "2027-01-04", time: "09:00", past: false }] });
    expect(document.querySelector("[data-part=first-gone]")).toHaveTextContent("The first time (31 December 2026 at 10 am) has gone by, so that message will not go. Only the reminder will go: 4 January 2027 at 9 am.");
    cleanup();
    draw();
    expect(document.querySelector("[data-part=first-gone]")).toBeNull();
    expect(document.querySelector("[data-part=name-warning]")).toBeNull();
    cleanup();
    draw({ nameNote: <p role="note" data-part="name-warning">{WORDS["msf.c.name.warn"]}</p> }); // (the page streams its own note in this place)
    expect(document.querySelector("[data-part=name-warning]")).toHaveTextContent("Is this about one child? This goes to every parent of the class.");
    expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeEnabled(); // (only a warning)
    cleanup();
    draw({ realOff: true, sendingOn: false });
    expect(document.querySelector("[data-part=real-off]")).toHaveTextContent("not switched on for real businesses yet");
    expect(document.querySelector("[data-part=sending-off]")).toBeNull(); // ('the messages will wait' is untrue for a real business here)
    expect(document.body.textContent).not.toMatch(/will wait/);
  });
  it("a saved audience that cannot be shown says so and Send waits (never 'The whole school' by guess)", () => {
    draw({ toProblem: "gone" });
    expect(document.querySelector("[data-part=to]")).toHaveTextContent("The class can't be shown. Press Change and choose it again.");
    expect(document.querySelector("[data-part=to]")).not.toHaveTextContent("The whole school");
    expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeDisabled();
    cleanup();
    draw({ toProblem: "retry" }); // (the class list could not be read: it may be a slow moment)
    expect(document.querySelector("[data-part=to]")).toHaveTextContent("Please try again.");
    expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeDisabled();
  });
  it("Send waits for the check of the names: 'We are still checking the names…'; it opens when the check answers, or after 8 seconds with 'We could not check every name'", async () => {
    vi.useFakeTimers();
    try {
      draw({ nameCheck: true, nameNote: null });
      expect(document.querySelector("[data-part=name-checking]")).toHaveTextContent("We are still checking the names…");
      expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeDisabled();
      act(() => { vi.advanceTimersByTime(NAME_CHECK_WAIT_MS - 100); });
      expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeDisabled();
      act(() => { vi.advanceTimersByTime(200); });
      expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeEnabled();
      expect(document.querySelector("[data-part=name-checking]")).toBeNull();
      expect(document.querySelector("[data-part=name-unchecked]")).toHaveTextContent("We could not check every name");
      cleanup();
      draw({ nameCheck: true, nameNote: <NameCheckDone /> }); // (the streamed note answered: nothing to say, Send opens at once)
      expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeEnabled();
      expect(document.querySelector("[data-part=name-checking]")).toBeNull();
      expect(document.querySelector("[data-part=name-unchecked]")).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });
  it("no second back link on this page (the app's own back button is the one)", () => {
    draw();
    expect(screen.queryByRole("link", { name: "Messages to parents" })).toBeNull();
  });
});

describe("a message after it was sent", () => {
  const RESULTS = { recipients: 31, replied: 0, by_state: { sent: 29 }, by_reason: {}, by_day: [], closed: {}, calls: {}, paid_after_reminder: { recipients: 0, amount_paise: 0 } };
  const campaign = (status: string) => ({ id: "c1", name: "Exam, Term 2", kind: "exam", status, recipients: 31, message_text: "Hello, Term 2 exams start on 5 January. – {{business}}" }) as never;
  const who = [{ id: "r1", contact_name: "Meena's parent", due_date: "2027-01-05" }] as never;
  const sims = [{ id: "s1", kind: "exam", contact_id: null, contact_name: "Meena's parent", language: "en", text: "Hello, Term 2 exams start on 5 January.", made_at: "2026-12-30T10:00:00Z" }];
  const show = (status: string, results: object, simulations: typeof sims | never[], extra: object = {}) =>
    render(<MessageResult base="/app/tenants/t1" words={WORDS} campaign={campaign(status)} results={results as never} simulations={simulations} who={who} school="Vidya Public School" {...extra} />);
  it("one page, no tabs: the message, who gets it, no money, steps or due day", () => {
    show("done", { ...RESULTS, by_state: { simulated: 1 } }, sims);
    expect(document.querySelector("[data-screen=message-result] [data-part=msg-bubble]")).toHaveTextContent("– Vidya Public School");
    expect(screen.getAllByText("Meena's parent").length).toBeGreaterThan(0);
    expect(screen.queryByRole("link", { name: /Overview|People|Check and approve|All messages|Messages to parents/ })).toBeNull();
    expect(document.body.textContent).not.toMatch(/5 Jan 2027|Paid|Steps|Planned|Day by day/);
    expect(screen.getByText("Parents")).toBeInTheDocument();
  });
  it("when some were really sent, it says 'N of these were simulated' (never 'nothing was sent')", () => {
    show("done", { ...RESULTS, by_state: { sent: 3, simulated: 2 } }, []);
    expect(screen.getByRole("heading", { name: "2 of these were simulated" })).toBeInTheDocument();
    expect(document.querySelector("[data-part=simulated]")).not.toHaveTextContent("Nothing left");
    expect(document.querySelector("[data-part=simulated]")).not.toHaveTextContent("The others were sent"); // (some may have failed or be waiting)
    expect(screen.queryByRole("heading", { name: "Simulated, nothing was sent" })).toBeNull();
  });
  it("'Simulated' is decided by the simulated COUNT beside the sent count; the list is a bonus: when it could not be read the page still says it, without the sentence about the list", () => {
    show("done", { ...RESULTS, by_state: { simulated: 2 } }, []);
    expect(screen.getByRole("heading", { name: "Simulated, nothing was sent" })).toBeInTheDocument();
    expect(document.querySelector("[data-part=simulated]")).toHaveTextContent("2 messages were simulated.");
    expect(document.querySelector("[data-part=simulated]")).not.toHaveTextContent("This is how they would have read");
    expect(screen.getByText("Sent")).toBeInTheDocument();
    expect(screen.getByText("Simulated")).toBeInTheDocument();
    cleanup();
    show("done", RESULTS, sims); // (a list but no simulated count: still shown, never hidden)
    expect(document.querySelector("[data-part=simulated]")).toHaveTextContent("Meena's parent");
    cleanup();
    show("done", RESULTS, []); // (a real business: no simulated box at all)
    expect(document.querySelector("[data-part=simulated]")).toBeNull();
  });
  it("messages that had passed their time are said; a planned or running message can be stopped after one question, a finished one cannot", async () => {
    const stop = vi.fn(async () => ({ ok: true as const }));
    show("running", RESULTS, [], { past: 2, canStop: true, stop });
    expect(document.querySelector("[data-part=past]")).toHaveTextContent("2 planned messages had already passed their time and were not sent.");
    fireEvent.click(screen.getByRole("button", { name: "Stop this message" }));
    expect(stop).not.toHaveBeenCalled();
    expect(screen.getByText(/Planned messages will not go\. Messages already sent cannot be taken back/)).toBeInTheDocument();
    fireEvent.click(document.querySelector("[data-part=stop-yes]") as HTMLElement);
    await waitFor(() => expect(stop).toHaveBeenCalledWith("c1"));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    cleanup();
    show("done", RESULTS, [], { canStop: true, stop });
    expect(document.querySelector("[data-part=stop]")).toBeNull();
    cleanup();
    show("running", RESULTS, [], { canStop: false, stop });
    expect(document.querySelector("[data-part=stop]")).toBeNull();
  });
});
