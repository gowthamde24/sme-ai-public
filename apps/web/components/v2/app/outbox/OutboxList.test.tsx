import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: () => undefined }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));

import { parseOutboxSummary, type OutboxMessage, type OutboxSummary } from "@/lib/api/outbox";
import { PRICE_JSON, SENT_JSON } from "@/lib/api/outbox-fixtures";

import type { Role } from "../today/types";
import { cardsOf } from "./message-card";
import { OutboxList, historyOf } from "./OutboxList";
import { BASE, FAILED, HELD, NOW, SENT, STOPPED, WAITING, WORDS, fakeOutboxActions, msg } from "./outbox-test-kit";
import type { OutboxTab } from "./reasons";

const show = (items: OutboxMessage[], { tab = "waiting" as OutboxTab, role = "owner" as Role, actions = fakeOutboxActions(), counts = null as OutboxSummary | null, quiet = null as { start: number; end: number } | null, filtered = false, lang = "en" } = {}) => {
  render(<OutboxList cards={cardsOf(items, WORDS, "", role === "owner" || role === "admin")} items={items} tab={tab} role={role} words={WORDS} lang={lang} now={NOW} actions={actions} leadBase={`${BASE}/leads`} counts={counts} quiet={quiet} filtered={filtered} />);
  return actions;
};
const open = async (name: RegExp | string) => act(async () => fireEvent.click(screen.getByRole("button", { name })));
const click = (name: string | RegExp) => act(async () => fireEvent.click(screen.getByRole("button", { name })));

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

const EV = (kind: string, at: string, actor: Record<string, unknown> = { kind: "system", user_id: null, name: null }, reason: string | null = null, reason_text: string | null = null) => ({ kind, reason, reason_text, at, actor });
const HISTORY = [
  EV("made", "2026-10-13T03:00:00Z", { kind: "assistant", user_id: "11111111-1111-4111-8111-111111111111", name: "Asha" }),
  EV("needs_approval", "2026-10-13T03:00:00Z", undefined, "category_other", "It is not one of the kinds that go automatically."),
  EV("approved", "2026-10-13T15:30:00Z", { kind: "person", user_id: "11111111-1111-4111-8111-111111111111", name: "Asha" }),
  EV("held", "2026-10-13T15:30:00Z", undefined, "quiet_hours", "Waiting for the morning: this business sends no messages during its quiet hours (India time)."),
  EV("sent", "2026-10-14T03:30:00Z", { kind: "worker", user_id: null, name: null }),
];

describe("the real history of a message (job BE on BB's events)", () => {
  it("reads the events when the row is opened and draws them instead of the history made from the times", async () => {
    const actions = fakeOutboxActions({ detail: vi.fn(async () => ({ ok: true as const, events: HISTORY })) });
    show([SENT()], { tab: "sent", actions, quiet: { start: 21, end: 9 } });
    await open(/DEMO Lakshmi Textiles/);
    expect(actions.detail).toHaveBeenCalledWith(SENT().id);
    const ol = document.querySelector("[data-history]") as HTMLElement;
    await vi.waitFor(() => expect(ol).toHaveAttribute("data-history", "events")); // its words are a chunk of their own
    expect(Array.from(ol.querySelectorAll("li")).map((li) => li.textContent)).toEqual([
      "13 Oct, 8:30 am · Made by your assistant",
      "13 Oct, 8:30 am · Waits for a person: Not a routine message",
      "13 Oct, 9 pm · Approved by Asha",
      "13 Oct, 9 pm · Held for the morning: nothing goes out from 9 pm to 9 am (India time)",
      "9 am · Sent by your assistant's checks",
    ]);
  });

  it("says the actual quiet hours when this person may read them, else the API's own sentence", async () => {
    const actions = fakeOutboxActions({ detail: vi.fn(async () => ({ ok: true as const, events: [HISTORY[3]] })) });
    show([SENT()], { tab: "sent", actions, quiet: null });
    await open(/DEMO Lakshmi Textiles/);
    expect(document.querySelector("[data-history] li")).toHaveTextContent("Waiting for the morning: this business sends no messages during its quiet hours (India time).");
  });

  it("says who did it by name when the API gives one, and 'a team member' when it does not (someone no longer a co-member)", async () => {
    const events = [EV("approved", "2026-10-14T03:00:00Z", { kind: "person", user_id: null, name: null }), EV("rejected", "2026-10-14T03:01:00Z", { kind: "person", user_id: "11111111-1111-4111-8111-111111111111", name: "Ravi" }), EV("edited", "2026-10-14T03:02:00Z", { kind: "person", user_id: null, name: null }), EV("made", "2026-10-14T02:00:00Z", { kind: "system", user_id: null, name: null }), EV("blocked", "2026-10-14T03:03:00Z", undefined, "stopped", "x"), EV("failed", "2026-10-14T03:04:00Z")];
    show([SENT()], { tab: "sent", actions: fakeOutboxActions({ detail: vi.fn(async () => ({ ok: true as const, events })) }) });
    await open(/DEMO Lakshmi Textiles/);
    expect(Array.from(document.querySelectorAll("[data-history] li")).map((li) => li.textContent!.split(" · ")[1])).toEqual(["Made from your own template", "Approved by a team member", "Ravi said not now", "Words edited by a team member", "Not sent: Customer said STOP", "WhatsApp did not take it"]);
  });

  it("while it is being read the row has the history made from its own times; if it cannot be read it keeps it", async () => {
    let release!: (v: unknown) => void;
    const actions = fakeOutboxActions({ detail: vi.fn(() => new Promise((r) => (release = r))) });
    show([SENT()], { tab: "sent", actions });
    await open(/DEMO Lakshmi Textiles/);
    expect(document.querySelector("[data-history]")).toHaveAttribute("data-history", "derived");
    await act(async () => release({ ok: false }));
    expect(document.querySelector("[data-history]")).toHaveAttribute("data-history", "derived");
    expect(document.querySelectorAll("[data-history] li").length).toBeGreaterThan(0);
  });

  it("a read that throws is the same as 'not available'; it is read once per row, not every time the row opens", async () => {
    const detail = vi.fn(async () => {
      throw new Error("down");
    });
    show([SENT()], { tab: "sent", actions: fakeOutboxActions({ detail }) });
    await open(/DEMO Lakshmi Textiles/);
    await open(/DEMO Lakshmi Textiles/);
    await open(/DEMO Lakshmi Textiles/);
    expect(detail).toHaveBeenCalledTimes(1);
    expect(document.querySelector("[data-history]")).toHaveAttribute("data-history", "derived");
  });
});

describe("the English gloss", () => {
  const withGloss = () => msg(PRICE_JSON as never, { gloss_en: "This saree costs ₹500 only." });
  it("is shown under the words of a message, marked as English, for whoever opens the row", async () => {
    show([withGloss()]);
    await open(/DEMO Lakshmi Textiles/);
    const g = document.querySelector("[data-part=gloss]") as HTMLElement;
    expect(g).toHaveTextContent("In English");
    expect(g).toHaveTextContent("This saree costs ₹500 only.");
    expect(g.querySelector("p[lang=en]")).not.toBeNull();
  });
  it("is not drawn when there is none", async () => {
    show([WAITING()]);
    await open(/DEMO Lakshmi Textiles/);
    expect(document.querySelector("[data-part=gloss]")).toBeNull();
  });
  it("editing the words drops the gloss (the API clears it too: it no longer says what the words say)", async () => {
    show([withGloss()]);
    await open(/DEMO Lakshmi Textiles/);
    await click("Edit");
    expect(document.querySelector("[data-part=gloss]")).toBeNull();
    fireEvent.change(screen.getByLabelText(/words/i), { target: { value: "కొత్త మాటలు ఇవి" } });
    await click("Save the new words");
    expect(document.querySelector("[data-part=gloss]")).toBeNull();
  });
});

describe("the due line of the Scheduled tab", () => {
  it("says how many are due now and how many are held for the morning, from the server's counts", () => {
    show([HELD()], { tab: "scheduled", counts: parseOutboxSummary({ waiting: 0, scheduled: 5, sent: 0, blocked: 0, due_now: 1, held_for_later: 4 }) });
    expect(document.querySelector("[data-part=due-line]")).toHaveTextContent("Due now: 1. Held for the morning: 4.");
  });
  it("without counts it keeps the general hint", () => {
    show([HELD()], { tab: "scheduled" });
    expect(document.querySelector("[data-part=due-line]")).toHaveTextContent("Messages held for quiet hours wait for the morning.");
  });
  it("an empty list under a filter says nothing matches", () => {
    show([], { tab: "sent", filtered: true });
    expect(screen.getByText("No message matches these filters.")).toBeInTheDocument();
    cleanup();
    show([], { tab: "sent" });
    expect(document.querySelector('[data-empty="sent"]')).not.toHaveTextContent("No message matches these filters.");
  });
});

describe("a message that carries photos (a catalogue send, job BC)", () => {
  const withPhotos = () => msg(SENT_JSON, { id: "11111111-aaaa-4aaa-8aaa-0000000000c1", media: [{ photo_id: "0f8a927d-1111-4a11-8a11-000000000001", position: 1, thumb_url: "https://s.example/1_t.jpg?token=a" }, { photo_id: "0f8a927d-1111-4a11-8a11-000000000002", position: 2, thumb_url: "https://s.example/2_t.jpg?token=b" }] });
  it("shows the thumbnails in order under the first line, lazily, with words for a screen reader", () => {
    show([withPhotos()], { tab: "sent" });
    const imgs = within(document.querySelector("li[data-status]") as HTMLElement).getAllByRole("img");
    expect(imgs.map((i) => i.getAttribute("src"))).toEqual(["https://s.example/1_t.jpg?token=a", "https://s.example/2_t.jpg?token=b"]);
    expect(imgs.map((i) => i.getAttribute("alt"))).toEqual(["Photo 1 of 2 sent with this message", "Photo 2 of 2 sent with this message"]);
    expect(imgs.every((i) => i.getAttribute("loading") === "lazy")).toBe(true);
  });
  it("a message without photos draws none", () => {
    show([SENT()], { tab: "sent" });
    expect(screen.queryByRole("img")).toBeNull();
  });
  it("opening the row keeps the photos and draws them larger", async () => {
    show([withPhotos()], { tab: "sent" });
    const before = document.querySelector("[data-part=message-photos] li")!.className;
    await open(/DEMO Lakshmi Textiles/);
    expect(screen.getAllByRole("img")).toHaveLength(2);
    expect(document.querySelector("[data-part=message-photos] li")!.className).not.toBe(before);
  });
});

describe("a row of the Outbox", () => {
  it("shows the reason in plain words, the channel, the language, the time, the customer and the first line", () => {
    show([WAITING()]);
    const row = screen.getByRole("listitem");
    expect(within(row).getByText("Mentions a price")).toBeInTheDocument();
    expect(within(row).getByText("WhatsApp")).toBeInTheDocument();
    expect(within(row).getByText(/Telugu/)).toBeInTheDocument();
    expect(within(row).getByText("8:42 am")).toBeInTheDocument();
    expect(within(row).getByText(/DEMO Lakshmi Textiles/)).toBeInTheDocument();
    expect(within(row).getByText("ఈ చీర ధర 500 రూపాయలు మాత్రమే.")).toHaveAttribute("lang", "te");
    expect(within(row).queryByText(/AI సహాయకుడి/)).toBeNull(); // only the first line
  });
  it("a message held for quiet hours says when it goes out", () => {
    show([HELD()], { tab: "scheduled" });
    expect(screen.getByText("Quiet hours")).toBeInTheDocument();
    expect(screen.getByText("Goes out at 15 Oct, 9 am")).toBeInTheDocument();
  });
  it.each([
    [STOPPED(), "Customer said STOP"],
    [FAILED(), "WhatsApp did not take it"],
    [SENT(), "Sent by your assistant on its own"],
  ])("a blocked, failed or sent message wears its own chip", (m, chip) => {
    show([m], { tab: "blocked" });
    expect(screen.getByText(chip)).toBeInTheDocument();
  });
  it("a customer with no name is 'a customer'", () => {
    show([msg(WAITING() as never, { customer: null })].map(() => WAITING()).map((m) => ({ ...m, customer: null })));
    expect(screen.getByText("a customer")).toBeInTheDocument();
  });
  it("opens in place to the full words, the flags and the history, and closes again", async () => {
    show([WAITING()]);
    expect(screen.queryByText(/AI సహాయకుడి/)).toBeNull();
    await open(/Mentions a price/);
    expect(screen.getByText(/AI సహాయకుడి/)).toBeInTheDocument();
    expect(screen.getByText("Mentions money")).toBeInTheDocument();
    expect(screen.getByText(/Why: It mentions money/)).toBeInTheDocument();
    expect(screen.getByText("The first message to a customer says it comes from your business's AI assistant.")).toBeInTheDocument();
    const history = screen.getByRole("list", { name: "History" });
    expect(within(history).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["8:42 am · Written by your assistant", "8:42 am · Waiting for a person: Mentions a price"]);
    expect(screen.getByRole("link", { name: "Open the lead" })).toHaveAttribute("href", `${BASE}/leads/${WAITING().lead_id}`);
    await open(/Mentions a price/);
    expect(screen.queryByText(/AI సహాయకుడి/)).toBeNull();
  });
  it("only one row is open at a time", async () => {
    show([WAITING(), STOPPED()], { tab: "waiting" });
    await open(/Mentions a price/);
    await open(/Customer said STOP/);
    expect(screen.queryByText(/AI సహాయకుడి/)).toBeNull();
    expect(screen.getByText(/Hello, would you like/, { selector: "p" })).toBeInTheDocument();
  });
  it("why it waits is in the person's language: our words for the API's closed reason, not its English sentence", async () => {
    show([WAITING()], { lang: "te" });
    await open(/Mentions a price/);
    expect(screen.getByText("Why: Mentions a price")).toBeInTheDocument(); // (the words given to this test are English; the point is which sentence is used)
    expect(screen.queryByText(/It mentions money/)).toBeNull();
  });
  it("a failed message says why in words", async () => {
    show([FAILED()], { tab: "blocked" });
    await open(/WhatsApp did not take it/);
    expect(screen.getByText("WhatsApp did not answer in time.")).toBeInTheDocument();
  });
  it("the whole row is a button at least 44 px high and says whether it is open", () => {
    show([WAITING()]);
    const b = screen.getByRole("button", { name: /Mentions a price/ });
    expect(b).toHaveAttribute("aria-expanded", "false");
    expect(b.className).toContain("min-h-11");
  });
  it("shows no number: the API gives none", () => {
    show([WAITING()]);
    expect(document.body.textContent).not.toMatch(/\+?\d[\d ]{9,}/);
  });
});

describe("the history of a message, from the times the API gives", () => {
  const h = (m: OutboxMessage) => historyOf(m, { words: WORDS, now: NOW, lang: "en" }).map((x) => x.text);
  it("queued, approved, sent, in time order", () => {
    expect(h(msg(SENT() as never, { edited_at: "2026-10-14T02:30:00Z", decided_at: "2026-10-14T03:00:00Z", reason: "owner_approved", created_at: "2026-10-14T01:00:00Z", sent_at: "2026-10-14T03:01:00Z", source: "assistant" }))).toEqual([
      "6:30 am · Written by your assistant",
      "8 am · Words changed by a person",
      "8:30 am · Approved by a person",
      "8:31 am · Sent",
    ]);
  });
  it("a held message ends with when it is held until; a rejected one with the person's 'not now'", () => {
    expect(h(HELD()).at(-1)).toBe("15 Oct, 9 am · Held until it goes out");
    expect(h(msg(STOPPED() as never, { reason: "owner_rejected", decided_at: "2026-10-14T01:00:00Z" })).at(-1)).toBe("6:30 am · A person said not now");
  });
  it("a message made by the shop's own template says so", () => {
    expect(h(msg(SENT() as never, { source: "system" }))[0]).toContain("Made from your own template");
  });
  it("blocked and failed end with 'Not sent' and 'Not delivered', each with the reason", () => {
    expect(h(STOPPED()).at(-1)).toBe("13 Oct, 9:30 pm · Not sent: Customer said STOP");
    expect(h(FAILED()).at(-1)).toContain("Not delivered: WhatsApp did not take it");
  });
});

describe("who may decide, and what the decision does", () => {
  it("the Owner and the Admin get Approve and send, Edit and Not now on a message that waits", async () => {
    for (const role of ["owner", "admin"] as const) {
      show([WAITING()], { role });
      await open(/Mentions a price/);
      expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual([expect.stringContaining("Mentions a price"), "Approve and send", "Edit", "Not now"]);
      cleanup();
    }
  });
  it.each(["sales", "viewer"] as const)("%s reads it and is told who decides", async (role) => {
    show([WAITING()], { role });
    await open(/Mentions a price/);
    expect(screen.queryByRole("button", { name: "Approve and send" })).toBeNull();
    expect(screen.getByText("Only the owner or an admin decides this.")).toBeInTheDocument();
  });
  it("a message that is not waiting has no decision buttons for anyone", async () => {
    show([SENT()], { tab: "sent" });
    await open(/Sent by your assistant/);
    expect(screen.queryByRole("button", { name: "Approve and send" })).toBeNull();
    expect(screen.queryByText("Only the owner or an admin decides this.")).toBeNull();
  });
  it("Approve and send calls approve with the id, the row leaves at once and a note says what really happened", async () => {
    let finish!: (v: { ok: true; message: string }) => void;
    const approve = vi.fn(() => new Promise<{ ok: true; message: string }>((r) => (finish = r)));
    show([WAITING()], { actions: fakeOutboxActions({ approve }) });
    await open(/Mentions a price/);
    await click("Approve and send");
    expect(approve).toHaveBeenCalledWith(WAITING().id);
    expect(screen.queryByRole("listitem")).toBeNull();
    expect(screen.queryByText("Sent to DEMO Lakshmi Textiles.")).toBeNull(); // no claim before the server answers
    await act(async () => finish({ ok: true, message: "Sent to DEMO Lakshmi Textiles." }));
    expect(screen.getByRole("status")).toHaveTextContent("Sent to DEMO Lakshmi Textiles.");
  });
  it("a list with one normal, one campaign_approved and one completely unknown reason: all three are shown, and the normal one can still be approved (review of #1719, 23 Dec)", async () => {
    const odd = msg(PRICE_JSON, { id: "11111111-aaaa-4aaa-8aaa-0000000000c1", reason: "brand_new_reason", flags: [], reason_text: "Some new rule." });
    const camp = msg(PRICE_JSON, { id: "11111111-aaaa-4aaa-8aaa-0000000000c2", reason: "campaign_approved", flags: [], reason_text: "Approved with its campaign." });
    expect(odd.reason).toBe("other");
    expect(camp.reason).toBe("campaign_approved");
    const actions = show([WAITING(), camp, odd]);
    expect(screen.getAllByRole("listitem").length).toBeGreaterThanOrEqual(3);
    await open(/Mentions a price/);
    await click("Approve and send");
    expect(actions.approve).toHaveBeenCalledWith(WAITING().id);
  });
  it("Not now calls reject", async () => {
    const actions = show([WAITING()]);
    await open(/Mentions a price/);
    await click("Not now");
    expect(actions.reject).toHaveBeenCalledWith(WAITING().id);
    expect(actions.approve).not.toHaveBeenCalled();
  });
  it("a refusal puts the row back with the reason, and without the second factor shows the way to Security", async () => {
    const approve = vi.fn(async () => ({ ok: false as const, error: "This needs your two-step code, if you turned it on. Nothing was changed.", mfa: true }));
    show([WAITING()], { actions: fakeOutboxActions({ approve }) });
    await open(/Mentions a price/);
    await click("Approve and send");
    expect(screen.getAllByRole("listitem").length).toBeGreaterThan(0); // the row is back (and still open)
    expect(screen.getByRole("alert")).toHaveTextContent("This needs your two-step code, if you turned it on.");
    expect(within(screen.getByRole("alert")).getByRole("link", { name: "Open Security" })).toHaveAttribute("href", "/app/security");
  });
  it("a card that is out of date makes the page read again", async () => {
    const reject = vi.fn(async () => ({ ok: false as const, error: "This changed meanwhile.", stale: true }));
    show([WAITING()], { actions: fakeOutboxActions({ reject }) });
    await open(/Mentions a price/);
    await click("Not now");
    expect(refresh).toHaveBeenCalled();
  });
  it("Edit changes the words in place, the message stays waiting, and a too-short text cannot be saved", async () => {
    const actions = show([WAITING()]);
    await open(/Mentions a price/);
    await click("Edit");
    const box = screen.getByLabelText(/Words/i);
    fireEvent.change(box, { target: { value: "x" } });
    expect(screen.getByRole("button", { name: "Save the new words" })).toBeDisabled();
    fireEvent.change(box, { target: { value: "ఈ చీర ధర 450 రూపాయలు." } });
    await click("Save the new words");
    expect(actions.edit).toHaveBeenCalledWith(WAITING().id, "ఈ చీర ధర 450 రూపాయలు.");
    expect(screen.getByText("ఈ చీర ధర 450 రూపాయలు.", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve and send" })).toBeInTheDocument();
  });
});

describe("Send what is due now", () => {
  it("is offered to the Owner and the Admin in the Scheduled tab only, calls dispatch and says how many went", async () => {
    const actions = show([HELD()], { tab: "scheduled" });
    expect(screen.getByText("Sends only what may go. Messages held for quiet hours wait for the morning.")).toBeInTheDocument();
    await click("Send what is due now");
    expect(actions.dispatch).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("status")).toHaveTextContent("2 sent.");
    expect(refresh).toHaveBeenCalled();
  });
  it("is not offered in the other tabs, or to Sales", () => {
    show([WAITING()], { tab: "waiting" });
    expect(screen.queryByRole("button", { name: "Send what is due now" })).toBeNull();
    cleanup();
    show([HELD()], { tab: "scheduled", role: "sales" });
    expect(screen.queryByRole("button", { name: "Send what is due now" })).toBeNull();
  });
  it("a refusal is shown in our words", async () => {
    const dispatch = vi.fn(async () => ({ ok: false as const, error: "Your role does not allow this. Nothing was changed." }));
    show([HELD()], { tab: "scheduled", actions: fakeOutboxActions({ dispatch }) });
    await click("Send what is due now");
    expect(screen.getByRole("status")).toHaveTextContent("Your role does not allow this.");
  });
});

describe("empty tabs", () => {
  it.each([
    ["waiting", "Nothing is waiting for you."],
    ["scheduled", "Nothing is held back for later."],
    ["sent", "Nothing was sent in this time."],
    ["blocked", "Nothing was blocked in this time."],
  ] as const)("%s says so, with the owl", (tab, text) => {
    show([], { tab });
    expect(screen.getByText(text)).toBeInTheDocument();
    expect(document.querySelector(`[data-empty="${tab}"] [data-orb]`)).not.toBeNull();
  });
});

describe("the person first, in every tab (owner, 27 Dec 2026: every card said 'a customer')", () => {
  const CONFIRMATION = "Lakshmi Narasimha Silks\n\nHello Meena,\nYour visit is booked for Mon, 28 Dec, 11 am.";
  it.each([
    ["waiting", WAITING()],
    ["scheduled", HELD()],
    ["sent", SENT()],
    ["blocked", STOPPED()],
    ["blocked", FAILED()],
  ] as [OutboxTab, OutboxMessage][])("%s: the name is the heading and opens the chat; the preview is not the shop's own name; the opened message keeps both", async (tab, m) => {
    const sent = [{ ...m, customer: "Meena R", text: CONFIRMATION }];
    render(<OutboxList cards={cardsOf(sent, WORDS, "Lakshmi Narasimha Silks", true)} items={sent} tab={tab} role="owner" words={WORDS} lang="en" now={NOW} actions={fakeOutboxActions()} leadBase={`${BASE}/leads`} />);
    const row = screen.getByRole("listitem");
    const name = within(within(row).getByRole("heading", { level: 2 })).getByRole("link", { name: "Meena R" });
    expect(name).toHaveAttribute("href", `${BASE}/chats/${m.lead_id}`);
    expect(name.className).not.toMatch(/(?<!no-)underline/);
    expect(name.closest("button")).toBeNull();
    expect(row.querySelector('[data-part="preview"]')!.textContent).toBe("Hello Meena, Your visit is booked for Mon, 28 Dec, 11 am.");
    await act(async () => fireEvent.click(row.querySelector("button[aria-expanded]")!));
    expect(within(row).getByRole("link", { name: "Meena R" })).toBeInTheDocument();
    expect(within(row).getAllByRole("link", { name: "Open the chat" })).toHaveLength(1);
  });
  it("only the number is known: its last three digits, in the reader's words", () => {
    show([{ ...SENT(), customer: "Customer ending 123" }], { tab: "sent" });
    expect(screen.getByRole("link", { name: "Customer ending 123" })).toBeInTheDocument();
  });
  const blocked = (reason: string, over: Partial<OutboxMessage> = {}) => ({ ...STOPPED(), reason, ...over }) as OutboxMessage;
  it.each([
    [blocked("stopped"), "Not sent: the customer asked for no more messages.", null, null],
    [blocked("owner_rejected"), "Not sent: a person decided not to send it.", null, null],
    [blocked("no_opt_in"), "Not sent: the customer has not agreed to WhatsApp messages yet.", "Ask for consent", "/customers/"],
    [blocked("no_phone"), "Not sent: no phone number is saved for this customer.", "Add the phone number", "/leads/"],
    [blocked("daily_limit"), "Not sent: this customer already got the most messages allowed in one day.", "Change the sending settings", "/settings?section=agent"],
    [blocked("send_failed", { status: "failed", failure_code: "not_configured" } as never), "WhatsApp is not connected, so it did not go.", "Connect WhatsApp", "/integrations/whatsapp"],
    [blocked("send_failed", { status: "failed", failure_code: "payment_needed" } as never), "WhatsApp is not delivering your messages. Add a payment method at Meta.", null, null],
    [blocked("send_failed", { status: "failed", failure_code: "window_closed" } as never), "The customer's 24 hours were over, so WhatsApp did not take it.", "Open the chat", "/chats/"],
  ])("Blocked: one plain sentence why, and a real button when there is something to do", (m, why, step, path) => {
    show([m], { tab: "blocked" });
    expect(document.querySelector('[data-part="why-blocked"]')).toHaveTextContent(why);
    const link = document.querySelector('[data-part="blocked-step"]');
    if (step === null) expect(link).toBeNull();
    else {
      expect(link).toHaveTextContent(step);
      expect(link!.getAttribute("href")).toContain(`${BASE}${path}`);
      expect(link!.className).toContain("border");
    }
  });
  it("Sales is not sent to settings only the Owner and an Admin may change", () => {
    show([blocked("daily_limit")], { tab: "blocked", role: "sales" });
    expect(document.querySelector('[data-part="blocked-step"]')).toBeNull();
  });
});
