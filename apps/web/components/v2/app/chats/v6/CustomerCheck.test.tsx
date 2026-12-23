import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => nav }));

import { wordsFor } from "@/i18n/app-words";
import { parseConversationPage, parseThread } from "@/lib/api/whatsapp";

import { CustomerCheck, type CustomerActions } from "./CustomerCheck";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});
const W = wordsFor("en", ["nc."]);
const L = "11111111-aaaa-4aaa-8aaa-000000000001";
const owner = (over: Partial<CustomerActions> = {}): CustomerActions => ({
  yes: vi.fn(async () => ({ ok: true as const })),
  check: vi.fn(async () => ({ ok: true as const, data: { canPress: true, refused: null, visits: ["2026-12-26T05:00:00Z"], otherContacts: 0 } })),
  mark: vi.fn(async () => ({ ok: true as const, data: { ignored: true, removed: true, contactsRemoved: 1, visitsCancelled: ["2026-12-26T05:00:00Z"], canSendAfterUndo: true } })),
  ...over,
});
const show = (ask: boolean, a: CustomerActions) => render(<CustomerCheck words={W} ask={ask} actions={a} listHref="/app/tenants/t/chats" />);
const press = (name: string | RegExp) => act(async () => void fireEvent.click(screen.getByRole("button", { name })));

describe("Is this a customer? (C1 #1719, owner's decision 23 Dec)", () => {
  it("reads customer_check and number_use only in their words", () => {
    const base = { lead_id: L, name: null, stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, items: [] };
    expect(parseThread({ ...base, customer_check: "ask" }).customerCheck).toBe("ask");
    expect(parseThread({ ...base, customer_check: "maybe" }).customerCheck).toBeNull();
    expect(parseConversationPage({ conversations: [{ lead_id: L, name: "R", company: null, last_at: "2026-12-23T10:00:00Z", last_direction: "in", preview: "Hi", window_open: true, window_expires_at: null, unread: true, stopped: false, customer_check: "ask" }], next_before: null }).conversations[0].customerCheck).toBe("ask");
  });
  it("Yes records the answer and reads the page again", async () => {
    const a = owner();
    show(true, a);
    expect(screen.getByRole("heading", { name: "Is this a customer?" })).toBeInTheDocument();
    await press("Yes");
    expect(a.yes).toHaveBeenCalled();
    expect(nav.refresh).toHaveBeenCalled();
  });
  it("Admin and Sales see only Yes; nothing at all once answered", () => {
    const { unmount } = show(true, { yes: vi.fn(), check: null, mark: null });
    expect(screen.queryByRole("button", { name: "Not a customer" })).toBeNull();
    unmount();
    const { container } = show(false, { yes: vi.fn(), check: null, mark: null });
    expect(container).toBeEmptyDOMElement();
  });
  it("Owner: the confirm says what happens (the visits it cancels), one request id per confirm, then what the API says really happened", async () => {
    const a = owner();
    show(true, a);
    await press("Not a customer");
    expect(a.check).toHaveBeenCalled();
    expect(screen.getByRole("group", { name: "Not a customer?" })).toHaveTextContent("removed here for good");
    expect(screen.getByRole("group", { name: "Not a customer?" })).toHaveTextContent("never call them");
    expect(screen.getByRole("group", { name: "Not a customer?" })).toHaveTextContent("These coming visits are cancelled:");
    await press("Yes, not a customer");
    expect(a.mark).toHaveBeenCalledWith(expect.stringMatching(/^[0-9a-f-]{36}$/));
    expect(screen.getByRole("status")).toHaveTextContent("Their messages were removed");
    expect(screen.getByRole("status")).toHaveTextContent("Coming visits cancelled: 1.");
    expect(nav.push).toHaveBeenCalledWith("/app/tenants/t/chats");
  });
  it("never says 'removed' unless the API says removed", async () => {
    const a = owner({ mark: vi.fn(async () => ({ ok: true as const, data: { ignored: true, removed: false, contactsRemoved: 0, visitsCancelled: [], canSendAfterUndo: true } })) });
    show(true, a);
    await press("Not a customer");
    await press("Yes, not a customer");
    expect(screen.getByRole("status")).toHaveTextContent("New messages from this number won't be saved.");
    expect(screen.getByRole("status")).not.toHaveTextContent("removed");
  });
  it.each([
    ["has_business_records", "This person has orders, quotes or money owed, so they can't be removed here."],
    ["no_number", "This person shows no number, so they can't be ignored yet."],
  ] as const)("refused before the press (%s): says why in plain words, no confirm", async (refused, sentence) => {
    const a = owner({ check: vi.fn(async () => ({ ok: true as const, data: { canPress: false, refused, visits: [], otherContacts: 0 } })) });
    show(true, a);
    await press("Not a customer");
    expect(screen.getByRole("alert")).toHaveTextContent(sentence);
    expect(screen.queryByRole("group")).toBeNull();
  });
  it("a refusal at the press (409) says nothing happened", async () => {
    const a = owner({ mark: vi.fn(async () => ({ ok: false as const, error: "has_business_records" as const })) });
    show(true, a);
    await press("Not a customer");
    await press("Yes, not a customer");
    expect(screen.getByRole("alert")).toHaveTextContent("orders, quotes or money owed");
    expect(nav.push).not.toHaveBeenCalled();
  });
  it("after the question is answered the Owner still reaches 'Not a customer'", () => {
    show(false, owner());
    expect(screen.getByRole("button", { name: "Not a customer" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Is this a customer?" })).toBeNull();
  });
});
