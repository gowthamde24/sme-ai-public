import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

const inboxAction = vi.fn();
vi.mock("@/app/staff/inbox-actions", () => ({ inboxAction: (...a: unknown[]) => inboxAction(...a) }));
vi.mock("@/app/staff/actions", () => ({ searchStaffAction: vi.fn(), confirmCodeAction: vi.fn() }));
vi.mock("@/app/staff/control-actions", () => ({ controlAction: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/contacts" }));

import { InboxActions } from "@/components/v2/app/staff/InboxActions";
import { InboxList } from "@/components/v2/app/staff/InboxList";
import { InboxThread } from "@/components/v2/app/staff/InboxThread";

import { parseInboxDetail, parseInboxList } from "./inbox";
import { INBOX } from "./inbox-words";

afterEach(() => {
  cleanup();
  inboxAction.mockReset();
});

// C1's answers (docs/contracts/admin-console-inbox.md, staging sme-api-00360)
const ID = "44444444-4444-4444-8444-444444444444";
const ROW = { id: ID, reference: "TQ-ABCDEFGH", name: "Visitor One", phone: "+91 98765 43210", email: "one@example.test", business_kind: "textiles", topic: "textiles", language: null, preview: "We sell sarees in Dharmavaram and miss calls after 8 pm…", status: "new", created_at: "2026-12-13T01:00:00+00:00", last_action_at: null, ticket_id: null, handled_by: null, good_time: "morning", call_ok: true };
const LIST = { items: [ROW, { ...ROW, id: "55555555-5555-4555-8555-555555555555", name: "Visitor Two", status: "replied", email: null }], counts: { new: 1, replied: 1, closed: 0 }, next_cursor: null };
const OLD = { items: [{ reference: "TQ-OLD00001", name: "Old Visitor", phone: "000", email: null, business_kind: null, good_time: null, sells: "Bricks", call_ok: false, created_at: "2026-12-10T10:00:00Z" }] };
const DETAIL = {
  request: { ...ROW, status: "replied", message: "We sell sarees in Dharmavaram and miss calls after 8 pm. Can you answer in Telugu?", handled_by: { id: "s1", name: "Anu S." } },
  ticket: null,
  replies: [{ id: "r1", at: "2026-12-13T02:00:00+00:00", staff: { id: "s1", name: "Anu S." }, subject: "Your message to Stack19", body: "Yes, in Telugu.", delivered: false }],
  notes: [{ id: "n1", at: "2026-12-13T01:30:00+00:00", staff: { id: "s2", name: "Gowtham" }, body: "Call after 11." }],
};
const EARLY = { items: [{ id: "11111111-1111-4111-8111-111111111111", name: "Console Rehearsal Textiles (test)", business_type: "textiles", city: "Anantapur", language: "en", created_at: "2026-12-13T01:47:10+00:00", hello_sent: true, status: "new", has_email: true, has_phone: false, last_action_at: null }], counts: { new: 1, reached: 0, set_up: 0, closed: 0 }, next_cursor: null };

describe("the inbox answers", () => {
  it("reads C1's list with counts, and today's older list (no id, no status: not openable)", () => {
    const l = parseInboxList(LIST, "contact");
    expect(l.counts).toEqual({ new: 1, replied: 1, closed: 0 });
    expect(l.items[0]).toMatchObject({ id: ID, status: "new", hasEmail: true, hasPhone: true, topic: "textiles" });
    const old = parseInboxList(OLD, "contact");
    expect(old.counts).toBeNull();
    expect(old.items[0]).toMatchObject({ id: null, status: "new", preview: "Bricks" });
    expect(parseInboxList(EARLY, "early").items[0]).toMatchObject({ status: "new", hasEmail: true, hasPhone: false });
    // the lists page with an object marker (C1, 13 Dec), passed back as before_at / before_id
    const paged = parseInboxList({ ...LIST, next_cursor: { before_at: "2026-12-12T09:00:00+00:00", before_id: ID } }, "contact");
    expect(paged.nextCursor).toBe(`before_at=2026-12-12T09%3A00%3A00%2B00%3A00&before_id=${ID}`);
  });
  it("reads one request: replies and notes in time order, a reply saved but not sent, who handled it", () => {
    const d = parseInboxDetail(DETAIL, "contact");
    expect(d.history.map((e) => e.kind)).toEqual(["note", "reply"]);
    expect(d.history[1]).toMatchObject({ delivered: false, subject: "Your message to Stack19" });
    expect(d.handledBy).toBe("Anu S.");
    expect(d.message).toContain("Telugu");
  });
});

describe("the screens", () => {
  it("the list: filter chips with counts, cards that open the request, never a phone number or e-mail", () => {
    const html = renderToStaticMarkup(<InboxList kind="contact" list={parseInboxList(LIST, "contact")} status="all" base="/staff/contacts" keep="" />);
    expect(html).toContain('href="/staff/contacts?status=new"');
    expect(html).toContain(`href="/staff/contacts/${ID}"`);
    expect(html).toContain("We sell sarees");
    expect(html).not.toContain("98765");
    expect(html).not.toContain("one@example.test");
    const old = renderToStaticMarkup(<InboxList kind="contact" list={parseInboxList(OLD, "contact")} status="all" base="/staff/contacts" keep="" />);
    expect(old).toContain("not switched on yet");
    expect(old).not.toContain('href="/staff/contacts/');
  });
  it("one request: the contact details, the full message, a reply that was not sent says so", () => {
    const html = renderToStaticMarkup(<InboxThread kind="contact" d={parseInboxDetail(DETAIL, "contact")} base="/staff/contacts" keep="" canned={[]} />);
    expect(html).toContain("+91 98765 43210");
    expect(html).toContain("Can you answer in Telugu?");
    expect(html).toContain("Saved, not sent. Send it again.");
  });
  it("reply: a saved reply goes into the box, the reply is sent as typed; no e-mail address is said in words", async () => {
    inboxAction.mockResolvedValueOnce({ ok: true, ticketId: null });
    render(<InboxActions kind="contact" id={ID} status="new" hasEmail hasTicket={false} subject="Your message to Stack19" canned={[{ id: "c1", title: "Thanks", body: "Thank you for writing." }]} keep="" w={INBOX} />);
    fireEvent.change(screen.getByLabelText("Saved replies"), { target: { value: "c1" } });
    expect((screen.getByLabelText("Message") as HTMLTextAreaElement).value).toBe("Thank you for writing.");
    fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Sent."));
    expect(inboxAction).toHaveBeenCalledWith("contact", ID, { action: "reply", subject: "Your message to Stack19", body: "Thank you for writing." });
    cleanup();
    inboxAction.mockResolvedValueOnce({ ok: false, failure: "no_email" });
    render(<InboxActions kind="contact" id={ID} status="new" hasEmail hasTicket={false} subject="S" canned={[]} keep="" w={INBOX} />);
    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "Hello there" } });
    fireEvent.change(screen.getByLabelText("Message"), { target: { value: "Hi" } });
    fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("gave no e-mail address");
    cleanup();
    render(<InboxActions kind="early" id={ID} status="closed" hasEmail={false} hasTicket={false} subject="S" canned={[]} keep="" w={INBOX} />);
    expect(screen.getByText(/gave only a phone number/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reopen" })).toBeInTheDocument();
    expect(screen.queryByText("Make a ticket")).toBeNull(); // early access has no ticket
  });
});

describe("the action check", () => {
  it("passes only what the screen could make", async () => {
    vi.resetModules();
    vi.doUnmock("@/app/staff/inbox-actions");
    const { checkInbox } = await import("@/app/staff/inbox-actions");
    expect(await checkInbox("contact", ID, { action: "reply", subject: "Hi there", body: "x" })).not.toBeNull();
    expect(await checkInbox("contact", ID, { action: "reply", subject: "Hi", body: "x" })).toBeNull();
    expect(await checkInbox("contact", ID, { action: "close", note: "" })).toBeNull();
    expect(await checkInbox("early", ID, { action: "ticket", tenantId: ID })).toBeNull();
    expect(await checkInbox("contact", "nope", { action: "reopen" })).toBeNull();
    expect(await checkInbox("other", ID, { action: "reopen" })).toBeNull();
  });
});
