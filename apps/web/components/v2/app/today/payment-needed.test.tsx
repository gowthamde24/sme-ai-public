import { cleanup, render, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
vi.mock("../visits/LazySlotPicker", async () => ({ SlotPicker: (await import("../visits/SlotPicker")).SlotPicker }));

import { parseNeedsYouItem, parseToday } from "@/lib/api/today";
import { needsSentence } from "@/lib/today-needs-sentence";
import { targetPaths } from "@/app/app/tenants/[tenantId]/target-path";

import { META_PAYMENT_URL, NeedsYou } from "./NeedsYou";
import { NeedsProvider } from "./needs-store";
import { NOW, U, WORDS, classic, fakeActions } from "./today-test-kit";

// The planner's contract (26 Dec 2026): kind whatsapp_payment_needed, customer "WhatsApp" (a fixed word, not a person), ref "payment", target {type: "whatsapp", id: the workspace}; Owner and Admin only.
const API_ITEM = { kind: "whatsapp_payment_needed", id: U, customer: "WhatsApp", city: null, agent: "followup_desk", summary: "WhatsApp cannot start conversations: your account at Meta has no payment method. Add one there, then send a message again.", ref: "payment", at: "2026-12-26T03:12:00Z", amount_paise: null, target: { type: "whatsapp", id: U }, from_test_call: false, call_back: null };
const CHATS = `/app/tenants/${U}/chats`;
afterEach(cleanup);

describe("Needs you: WhatsApp cannot start conversations (the account at Meta has no payment method)", () => {
  it("reads the API's item with the new whatsapp target and keeps it as its own kind; an older web would have skipped it", () => {
    expect(parseNeedsYouItem(API_ITEM)).toMatchObject({ kind: "whatsapp_payment_needed", target: { type: "whatsapp", id: U } });
    const today = parseToday({ cards: { waiting: 1, money_held_paise: 0, orders_open: 0 }, needs_you: [API_ITEM], recent: [] });
    expect(today.needs_you.map((i) => i.kind)).toEqual(["whatsapp_payment_needed"]);
  });

  it("the quiet button's address is the shop's chats", async () => {
    const path = await targetPaths("token", U, [{ type: "whatsapp", id: U }]);
    expect(path({ type: "whatsapp", id: U })).toBe(CHATS);
  });

  it("the main button opens Meta's payment page in a new tab (the same address for every shop), the quiet one the chats; no 'Open customer', no 'Not a customer'", () => {
    const card = classic({ kind: "whatsapp_payment_needed", customer: "WhatsApp", city: null, agent: "followup_desk", summary: API_ITEM.summary, amount_paise: null, target: { type: "whatsapp", id: U }, href: CHATS });
    render(
      <NeedsProvider initial={[{ ...card, key: `whatsapp_payment_needed-${U}` }]} waiting={1}>
        <NeedsYou words={WORDS} role="owner" actions={fakeActions()} now={NOW} lang="en" />
      </NeedsProvider>,
    );
    const row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(row).toHaveTextContent("WhatsApp cannot start conversations");
    const main = within(row).getByRole("link", { name: "Add payment" });
    expect(main).toHaveAttribute("href", "https://business.facebook.com/billing_hub/payment_settings/");
    expect(main).toHaveAttribute("href", META_PAYMENT_URL);
    expect(main).toHaveAttribute("target", "_blank");
    expect(main.getAttribute("rel")).toContain("noopener");
    expect(main.getAttribute("href")).not.toContain(U);
    expect(within(row).getByRole("link", { name: "Open chats" })).toHaveAttribute("href", CHATS);
    expect(row).not.toHaveTextContent(/Open customer|Not a customer/);
  });

  it("the sentence is our own words in every language (te/hi/kn draft), made from ref 'payment'", () => {
    expect(needsSentence({ kind: "whatsapp_payment_needed", ref: "payment", summary: API_ITEM.summary } as never, WORDS, () => "")).toBe("Your WhatsApp account at Meta has no payment method. Add one in WhatsApp Manager, then send your first message again.");
  });

  it("while replies are refused too (ref 'payment_replies') it says so, on the row and as the sentence, with the same two buttons", () => {
    const summary = "WhatsApp is not delivering your messages. Add a payment method at Meta.";
    const card = classic({ kind: "whatsapp_payment_needed", ref: "payment_replies", customer: "WhatsApp", city: null, agent: "followup_desk", summary, amount_paise: null, target: { type: "whatsapp", id: U }, href: CHATS });
    render(
      <NeedsProvider initial={[{ ...card, key: `whatsapp_payment_needed-${U}` }]} waiting={1}>
        <NeedsYou words={WORDS} role="owner" actions={fakeActions()} now={NOW} lang="en" />
      </NeedsProvider>,
    );
    const row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(row).toHaveTextContent(summary);
    expect(row).not.toHaveTextContent("first message");
    expect(within(row).getByRole("link", { name: "Add payment" })).toHaveAttribute("href", META_PAYMENT_URL);
    expect(needsSentence({ kind: "whatsapp_payment_needed", ref: "payment_replies", summary } as never, WORDS, () => "")).toBe(summary);
  });
});
