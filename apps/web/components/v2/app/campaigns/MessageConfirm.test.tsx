import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

import { MessageConfirm } from "./MessageConfirm";
import { MessageResult } from "./MessageResult";

const WORDS: Record<string, string> = {
  "msg.title": "Messages to parents", "msg.back": "Messages to parents", "msf.c.title": "Check and send", "msf.c.sub": "You send it once.", "msf.c.parents": "{n} parents get this message.", "msf.c.skipped": "{n} parents have no number and are skipped.", "msf.c.when": "When", "msf.c.text": "The message",
  "msf.c.send": "Send to {n} parents", "msf.c.send.demo": "Try it, nothing is really sent", "msf.c.change": "Change", "msf.c.owner": "Only the Owner sends.", "msf.c.none": "No parent could be reached.", "msf.c.fix": "Not ready: {why}",
  "msf.goes.fee": "Goes on each parent's own due day at {time}.", "msf.goes.today": "Goes today at {time}.", "msf.goes.day": "Goes on {day} at {time}.", "msf.goes.tomorrow": "Goes tomorrow at {time}.", "msf.c.to": "To", "msf.c.once": "and once more on {day} at 9 am.", "msf.c.once.fee": "and once more the day before, at 9 am.", "msf.who.all": "The whole school", "msf.who.fee.short": "The parents who still owe a fee", "today.err.generic": "Something went wrong.",
  "msf.r.result": "What happened", "msf.r.texts": "The message", "msf.r.who": "Who gets it", "msg.parents": "{n} parents", "camp.status.done": "Done", "camp.kind.exam": "Exam", "camp.sim.more": "and {n} more", "vi.lang.code": "en",
  "camp.res.parents": "Parents", "camp.sim.title": "Simulated, nothing was sent", "camp.sim.sub": "Demo: {n} messages.", "camp.sim.unknown": "A parent", "camp.sim.nowords": "Never kept.", "camp.res.people": "People", "camp.res.sent": "Sent", "camp.res.delivered": "Delivered", "camp.res.read": "Read", "camp.res.replied": "Replied", "camp.res.paid": "Paid", "camp.res.steps": "Steps", "camp.res.none": "Nothing yet",
};
const draw = (over: Partial<React.ComponentProps<typeof MessageConfirm>> = {}) =>
  render(<MessageConfirm base="/app/tenants/t1" words={WORDS} campaignId="c1" kind="exam" lang="en" parents={31} bodies={["Hello, Term 2 exams start on 5 January. – Vidya Public School"]} times={["10:15 am"]} sha={"a".repeat(64)} issues={[]} demo={false} canSend approve={vi.fn(async () => ({ ok: true as const }))} {...over} />);
afterEach(() => { cleanup(); push.mockClear(); sessionStorage.clear(); });

describe("the page before a message goes", () => {
  it("says how many parents, when, the message as they read it, and sends once to the result page", async () => {
    const approve = vi.fn(async () => ({ ok: true as const }));
    draw({ approve });
    expect(screen.getByText("31 parents get this message.")).toBeInTheDocument();
    expect(document.querySelector("[data-part=when]")).toHaveTextContent("10:15 am");
    expect(document.querySelector("[data-part=msg-bubble]")).toHaveTextContent("Term 2 exams start on 5 January");
    fireEvent.click(screen.getByRole("button", { name: "Send to 31 parents" }));
    await waitFor(() => expect(approve).toHaveBeenCalledWith("c1", "a".repeat(64)));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app/tenants/t1/announcements/c1"));
  });
  it("a demo business says 'Try it, nothing is really sent'", () => {
    draw({ demo: true });
    expect(screen.getByRole("button", { name: "Try it, nothing is really sent" })).toBeInTheDocument();
  });
  it("what stands in the way is said and the button waits; nobody to reach says so; a refusal (second code) is said", async () => {
    draw({ issues: ["The message has no approved WhatsApp template yet."] });
    expect(screen.getByRole("alert")).toHaveTextContent("Not ready: The message has no approved WhatsApp template yet.");
    expect(screen.getByRole("button", { name: "Send to 31 parents" })).toBeDisabled();
    cleanup();
    draw({ parents: 0 });
    expect(screen.getByText("No parent could be reached.")).toBeInTheDocument();
    cleanup();
    draw({ approve: vi.fn(async () => ({ ok: false as const, error: "Sign in again with your second code." })) });
    fireEvent.click(screen.getByRole("button", { name: "Send to 31 parents" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("second code");
    expect(push).not.toHaveBeenCalled();
  });
  it("only the Owner sends; others read it. Change goes back to the form of this kind with the answers kept", () => {
    draw({ canSend: false });
    expect(screen.queryByRole("button", { name: /Send to/ })).toBeNull();
    expect(screen.getByText("Only the Owner sends.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Change" })).toHaveAttribute("href", "/app/tenants/t1/announcements/new?kind=exam&from=c1");
  });
  it("says to whom (the class) and the reminder: 'and once more on 4 January 2027 at 9 am'", async () => {
    sessionStorage.setItem("msg:c1", JSON.stringify({ fields: { title: "Term 2", first: "2027-01-05", last: "2027-01-16", time: "", place: "", teacher: "", note: "", link: "" }, when: { mode: "day", day: "2027-01-02", time: "10:00", remind: true }, skipped: 2, className: "Class 5 A" }));
    draw();
    await waitFor(() => expect(document.querySelector("[data-part=to]")).toHaveTextContent("To: Class 5 A"));
    expect(document.querySelector("[data-part=when]")).toHaveTextContent("Goes on 2 January 2027 at 10 am. and once more on 4 January 2027 at 9 am.");
  });
  it("the whole school when no class was chosen, and the parents who owe for a fee reminder", () => {
    draw();
    expect(document.querySelector("[data-part=to]")).toHaveTextContent("To: The whole school");
    cleanup();
    draw({ kind: "fee_due", times: ["9 am", "10 am"] });
    expect(document.querySelector("[data-part=to]")).toHaveTextContent("To: The parents who still owe a fee");
    expect(document.querySelector("[data-part=when]")).toHaveTextContent("and once more the day before, at 9 am.");
  });
  it("no second back link on this page (the app's own back button is the one)", () => {
    draw();
    expect(screen.queryByRole("link", { name: "Messages to parents" })).toBeNull();
  });
  it("a fee reminder goes on each parent's own due day", () => {
    draw({ kind: "fee_due", times: ["10 am"] });
    expect(document.querySelector("[data-part=when]")).toHaveTextContent("Goes on each parent's own due day at 10 am.");
  });
  it("after the send: one page, no tabs; the demo says Simulated, nothing was sent; the message and who gets it", () => {
    const campaign = { id: "c1", name: "Exam, Term 2", kind: "exam", status: "done", recipients: 31, message_text: "Hello, Term 2 exams start on 5 January. – {{business}}" } as never;
    const results = { recipients: 31, replied: 0, by_state: {}, by_reason: {}, by_day: [], closed: {}, calls: {}, paid_after_reminder: { recipients: 0, amount_paise: 0 } } as never;
    const sims = [{ id: "s1", kind: "exam", contact_id: null, contact_name: "Meena's parent", language: "en", text: "Hello, Term 2 exams start on 5 January.", made_at: "2026-12-30T10:00:00Z" }];
    const who = [{ id: "r1", contact_name: "Meena's parent", due_date: "2027-01-05" }] as never;
    render(<MessageResult base="/app/tenants/t1" words={WORDS} campaign={campaign} results={results} simulations={sims} who={who} school="Vidya Public School" />);
    expect(screen.getByRole("heading", { name: "Simulated, nothing was sent" })).toBeInTheDocument();
    expect(document.querySelector("[data-screen=message-result] [data-part=msg-bubble]")).toHaveTextContent("– Vidya Public School");
    expect(screen.getAllByText("Meena's parent").length).toBeGreaterThan(0);
    expect(screen.queryByRole("link", { name: /Overview|People|Check and approve|All messages|Messages to parents/ })).toBeNull(); // (no tabs, and no second back link: the app's own back button is the one)
    expect(document.body.textContent).not.toMatch(/5 Jan 2027|Paid|Steps|Planned|Day by day/); // (a notice has no due day, no money and no steps)
    expect(screen.getByText("Parents")).toBeInTheDocument();
  });
});
