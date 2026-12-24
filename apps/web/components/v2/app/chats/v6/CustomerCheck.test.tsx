import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => nav }));

import { wordsFor } from "@/i18n/app-words";
import { parseAccount, parseConversationPage, parseThread } from "@/lib/api/whatsapp";

import { readTyped, typedKey, typeText } from "@/lib/chats/typed-store";
import { CustomerCheck, type CustomerActions } from "./CustomerCheck";
import { NotCustomerResult, showNotCustomerResult } from "./NotCustomerResult";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  showNotCustomerResult(null);
});
const W = wordsFor("en", ["nc.", "today.err."], ["dta.btn.working"]);
const L = "11111111-aaaa-4aaa-8aaa-000000000001";
const DONE = { ignored: true, removed: true, contactsRemoved: 1, visitsCancelled: ["2026-12-26T05:00:00Z"], canSendAfterUndo: true };
const owner = (over: Partial<CustomerActions> = {}): CustomerActions => ({
  yes: vi.fn(async () => ({ ok: true as const })),
  check: vi.fn(async () => ({ ok: true as const, data: { canPress: true, refused: null, visits: ["2026-12-26T05:00:00Z"], otherContacts: 2 } })),
  mark: vi.fn(async () => ({ ok: true as const, data: DONE })),
  ...over,
});
let n = 0;
const show = (ask: boolean, a: CustomerActions, leadId = `11111111-aaaa-4aaa-8aaa-00000000${String(100 + ++n).padStart(4, "0")}`) => ({ leadId, ...render(<CustomerCheck words={W} ask={ask} actions={a} listHref="/app/tenants/t/chats" leadId={leadId} userId="u1" name="Lakshmi Amma" />) });
const press = (name: string | RegExp) => act(async () => void fireEvent.click(screen.getByRole("button", { name })));

describe("the readers (C1 #1719)", () => {
  it("customer_check: missing = undefined (an older API: nothing is drawn), null = never asked", () => {
    const base = { lead_id: L, name: null, stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, items: [] };
    expect(parseThread({ ...base, customer_check: "ask" }).customerCheck).toBe("ask");
    expect(parseThread({ ...base, customer_check: null }).customerCheck).toBeNull();
    expect(parseThread(base).customerCheck).toBeUndefined();
    expect(parseConversationPage({ conversations: [{ lead_id: L, name: "R", company: null, last_at: "2026-12-23T10:00:00Z", last_direction: "in", preview: "Hi", window_open: true, window_expires_at: null, unread: true, stopped: false, customer_check: "ask" }], next_before: null }).conversations[0].customerCheck).toBe("ask");
  });
  it("a check answer missing the other contacts or the visits never opens the confirm", async () => {
    const { checkNotCustomer } = await import("@/lib/api/whatsapp");
    const client = await import("@/lib/api/client");
    const spy = vi.spyOn(client, "apiRequest");
    for (const body of [{ can_press: true, refused: null, visits: [] }, { can_press: true, refused: null, other_contacts: 0 }]) {
      spy.mockResolvedValueOnce(body as never);
      expect(await checkNotCustomer("tok", "11111111-1111-4111-8111-111111111111", L)).toMatchObject({ canPress: false, refused: "incomplete" });
    }
    for (const body of [{ can_press: true, refused: null, visits: [], other_contacts: -1 }, { can_press: true, refused: null, visits: [{ starts_at: "soon" }], other_contacts: 0 }]) {
      spy.mockResolvedValueOnce(body as never);
      expect(await checkNotCustomer("tok", "11111111-1111-4111-8111-111111111111", L)).toMatchObject({ canPress: false, refused: "incomplete" });
    }
    spy.mockResolvedValueOnce({ can_press: true, refused: null, visits: [], other_contacts: 1 } as never);
    expect(await checkNotCustomer("tok", "11111111-1111-4111-8111-111111111111", L)).toMatchObject({ canPress: true, refused: null, otherContacts: 1 });
    spy.mockRestore();
  });
  it("number_use: missing = undefined, not answered = null", () => {
    const A = { configured: true, status: "active", waba_id: "1", phone_number_id: "2", display_phone: null, coexistence: true, token_ref: "T", token_available: true, updated_at: null };
    expect((parseAccount(A) as { number_use?: unknown }).number_use).toBeUndefined();
    expect((parseAccount({ ...A, number_use: null }) as { number_use?: unknown }).number_use).toBeNull();
    expect((parseAccount({ ...A, number_use: "shared" }) as { number_use?: unknown }).number_use).toBe("shared");
  });
});

describe("Is this a customer? (owner's decision, 23 Dec; review of #1733)", () => {
  it("Yes records the answer and reads the page again", async () => {
    const a = owner();
    show(true, a);
    await press("Yes");
    expect(a.yes).toHaveBeenCalled();
    expect(nav.refresh).toHaveBeenCalled();
  });
  it("Admin and Sales see only Yes, with a line that the owner can say no; nothing once answered", () => {
    const { unmount } = show(true, { yes: vi.fn(), check: null, mark: null });
    expect(screen.queryByRole("button", { name: "Not a customer" })).toBeNull();
    expect(screen.getByText("Only the owner can mark someone as not a customer.")).toBeInTheDocument();
    unmount();
    const { container } = show(false, { yes: vi.fn(), check: null, mark: null });
    expect(container).toBeEmptyDOMElement();
  });
  it("the confirm names the person, says they and every other contact with the number are removed, lists the visits; the button is 'Yes, remove'; focus moves to it", async () => {
    show(true, owner());
    await press("Not a customer");
    const c = screen.getByRole("group", { name: "Not a customer: Lakshmi Amma?" });
    expect(c).toHaveTextContent("Lakshmi Amma is removed from your customers. 2 other contacts with this number are removed too.");
    expect(c).toHaveTextContent("removed here for good");
    expect(c).toHaveTextContent("These coming visits are cancelled:");
    expect(screen.getByRole("button", { name: "Yes, remove" })).toBeInTheDocument();
    expect(document.activeElement).toBe(c);
  });
  it("what was typed in that chat is forgotten once it is done, never when it was refused", async () => {
    const mark = vi.fn().mockResolvedValueOnce({ ok: false, error: "has_business_records" }).mockResolvedValueOnce({ ok: true, data: DONE });
    const { leadId } = show(true, owner({ mark }));
    const key = typedKey("u1", leadId);
    typeText(key, "Half a reply");
    typeText(typedKey("u1", "another-chat"), "Kept");
    await press("Not a customer");
    await press("Yes, remove");
    expect(readTyped(key).text).toBe("Half a reply");
    if (!screen.queryByRole("button", { name: "Yes, remove" })) await press("Not a customer");
    await press("Yes, remove");
    expect(readTyped(key).text).toBe("");
    expect(readTyped(typedKey("u1", "another-chat")).text).toBe("Kept");
  });
  it("after the press: what the API says, shown OUTSIDE the chat, and it stays when the chat itself is gone, until OK", async () => {
    const a = owner();
    render(<NotCustomerResult okLabel="OK" userId="u1" tenantId="t" />);
    const { unmount, leadId } = show(true, a);
    window.history.pushState({}, "", `/app/tenants/t/chats/${leadId}`); // still on this chat: the list opens
    await press("Not a customer");
    await press("Yes, remove");
    expect(a.mark).toHaveBeenCalledWith(expect.stringMatching(/^[0-9a-f-]{36}$/));
    expect(nav.push).toHaveBeenCalledWith("/app/tenants/t/chats");
    unmount(); // the erase removed the chat (and its key changed): the result must not go with it
    expect(screen.getByRole("status")).toHaveTextContent("Lakshmi Amma: Done. Their messages were removed");
    expect(screen.getByRole("status")).toHaveTextContent("Coming visits cancelled: 1.");
    await press("OK");
    expect(screen.queryByRole("status")).toBeNull();
  });
  it("the result belongs to its shop: after switching to another shop it is not drawn there", async () => {
    const { unmount: other } = render(<NotCustomerResult okLabel="OK" userId="u1" tenantId="another-shop" />);
    const { unmount } = show(true, owner());
    await press("Not a customer");
    await press("Yes, remove");
    unmount();
    expect(screen.queryByRole("status")).toBeNull();
    other();
    render(<NotCustomerResult okLabel="OK" userId="u1" tenantId="t" />);
    expect(screen.getByRole("status")).toHaveTextContent("Lakshmi Amma:");
  });
  it("the result belongs to the person who pressed: signing out forgets it, and an answer that comes later is not drawn for the next person", async () => {
    render(<NotCustomerResult okLabel="OK" userId="u1" tenantId="t" />);
    show(true, owner());
    await press("Not a customer");
    await press("Yes, remove");
    expect(screen.getByRole("status")).toHaveTextContent("Lakshmi Amma:");
    act(() => void window.dispatchEvent(new Event("sme:left")));
    expect(screen.queryByRole("status")).toBeNull();
    cleanup();
    let answer: (v: { ok: true; data: typeof DONE }) => void = () => undefined;
    show(true, owner({ mark: vi.fn(() => new Promise<{ ok: true; data: typeof DONE }>((r) => (answer = r))) }));
    await press("Not a customer");
    await press("Yes, remove");
    cleanup();
    window.dispatchEvent(new Event("sme:left"));
    await act(async () => answer({ ok: true, data: DONE }));
    render(<NotCustomerResult okLabel="OK" userId="u2" tenantId="t" />);
    expect(document.body).not.toHaveTextContent("Lakshmi Amma");
  });
  it("a lost answer on the first step never says 'whether it was done' (nothing was done yet)", async () => {
    show(true, owner({ check: vi.fn(async () => ({ ok: false as const, error: "unknown" as const })) }));
    await press("Not a customer");
    expect(screen.getByRole("alert")).toHaveTextContent("That did not go through. Try again.");
    expect(screen.getByRole("alert")).not.toHaveTextContent("whether it was done");
  });
  it("never says 'removed' unless the API says removed", async () => {
    render(<NotCustomerResult okLabel="OK" userId="u1" tenantId="t" />);
    show(true, owner({ mark: vi.fn(async () => ({ ok: true as const, data: { ...DONE, removed: false, visitsCancelled: [] } })) }));
    await press("Not a customer");
    await press("Yes, remove");
    expect(screen.getByRole("status")).toHaveTextContent("New messages from this number won't be saved.");
    expect(screen.getByRole("status")).not.toHaveTextContent("removed");
  });
  it("a lost answer never says 'Nothing was changed'; pressing again sends the SAME request id (also after Cancel and a redraw)", async () => {
    const mark = vi.fn().mockResolvedValueOnce({ ok: false, error: "unknown" }).mockResolvedValueOnce({ ok: true, data: DONE });
    const a = owner({ mark });
    const { leadId, unmount } = show(true, a);
    await press("Not a customer");
    await press("Yes, remove");
    expect(screen.getByRole("alert")).toHaveTextContent("We could not confirm whether it was done. Press again to check.");
    expect(screen.getByRole("alert")).not.toHaveTextContent("Nothing was changed");
    await press("Cancel");
    unmount();
    show(true, a, leadId);
    await press("Not a customer");
    await press("Yes, remove");
    expect(mark.mock.calls[1][0]).toBe(mark.mock.calls[0][0]);
  });
  it("a real refusal at the press drops the id: a later press is a new one", async () => {
    const mark = vi.fn().mockResolvedValueOnce({ ok: false, error: "has_business_records" }).mockResolvedValueOnce({ ok: true, data: DONE });
    show(true, owner({ mark }));
    await press("Not a customer");
    await press("Yes, remove");
    expect(screen.getByRole("alert")).toHaveTextContent("business records");
    expect(screen.getByRole("alert")).toHaveTextContent("Nothing was changed.");
    await press("Yes, remove");
    expect(mark.mock.calls[1][0]).not.toBe(mark.mock.calls[0][0]);
  });
  it.each([
    ["erasure_key_missing", "Please contact support."],
    ["mfa", "two-step code"],
    ["forbidden", "Only the owner can do this."],
    ["gone", "This person is no longer here."],
  ] as const)("%s at the press has its own sentence", async (error, text) => {
    show(true, owner({ mark: vi.fn(async () => ({ ok: false as const, error })) }));
    await press("Not a customer");
    await press("Yes, remove");
    expect(screen.getByRole("alert")).toHaveTextContent(text);
    expect(screen.getByRole("alert")).not.toHaveTextContent("Try again");
  });
  it.each([
    ["has_business_records", { canPress: false, refused: "has_business_records" }, "admissions, fees or money owed"],
    ["no_number", { canPress: false, refused: "no_number" }, "This person shows no number, so they can't be ignored yet."],
    ["an unknown refusal", { canPress: false, refused: "other" }, "This can't be done for this person."],
    ["an incomplete answer", { canPress: false, refused: "incomplete" }, "This can't be checked right now."],
    ["can_press false with no reason", { canPress: false, refused: null }, "This can't be done for this person."],
  ] as const)("refused before the press (%s): never opens the confirm", async (_n, data, sentence) => {
    show(true, owner({ check: vi.fn(async () => ({ ok: true as const, data: { visits: [], otherContacts: 0, ...data } })) }));
    await press("Not a customer");
    expect(screen.getByRole("alert")).toHaveTextContent(sentence);
    expect(screen.queryByRole("group")).toBeNull();
  });
  it("a double press sends once", async () => {
    let finish!: (v: unknown) => void;
    const mark = vi.fn(() => new Promise((r) => (finish = r)));
    show(true, owner({ mark: mark as unknown as CustomerActions["mark"] }));
    await press("Not a customer");
    const go = screen.getByRole("button", { name: "Yes, remove" });
    await act(async () => {
      fireEvent.click(go);
      fireEvent.click(go);
    });
    expect(screen.getByRole("button", { name: "Working…" })).toBeDisabled();
    await act(async () => finish({ ok: true, data: DONE }));
    expect(mark).toHaveBeenCalledTimes(1);
  });
  it("after the question is answered the Owner still reaches 'Not a customer'", () => {
    show(false, owner());
    expect(screen.getByRole("button", { name: "Not a customer" })).toBeInTheDocument();
  });
});
