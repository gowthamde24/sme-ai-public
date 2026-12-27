import { cleanup, render, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
vi.mock("../visits/LazySlotPicker", async () => ({ SlotPicker: (await import("../visits/SlotPicker")).SlotPicker }));

import { parseNeedsYouItem } from "@/lib/api/today";
import { needsSentence } from "@/lib/today-needs-sentence";

import { NeedsYou } from "./NeedsYou";
import { NeedsProvider } from "./needs-store";
import { NOW, U, WORDS, classic, fakeActions } from "./today-test-kit";

// migration 20261231998844: the automatic reply handled 5,000 messages in 24 hours and pauses; the Owner and Admin are told once and can answer themselves
const SUMMARY = "Automatic replies are paused: very many messages in the last 24 hours. You can answer your customers yourself. They start again by themselves.";
const API_ITEM = { kind: "auto_replies_paused", id: U, customer: "WhatsApp", city: null, agent: "followup_desk", summary: SUMMARY, ref: "auto_replies", at: "2026-12-27T03:12:00Z", amount_paise: null, target: { type: "whatsapp", id: U }, from_test_call: false, call_back: null };
const CHATS = `/app/tenants/${U}/chats`;
afterEach(cleanup);

describe("Needs you: the automatic replies paused", () => {
  it("is read as its own kind, with our words", () => {
    expect(parseNeedsYouItem(API_ITEM)).toMatchObject({ kind: "auto_replies_paused", target: { type: "whatsapp", id: U } });
    expect(needsSentence({ kind: "auto_replies_paused", ref: "auto_replies", summary: SUMMARY } as never, WORDS, () => "")).toBe(SUMMARY);
  });

  it("names the away message when that is what pauses (migration 20261231998850)", () => {
    const away = { ...API_ITEM, ref: "away_message", summary: "The away message is paused: very many messages in the last 24 hours. You can answer your customers yourself. It starts again by itself." };
    expect(needsSentence({ kind: "auto_replies_paused", ref: "away_message", summary: away.summary } as never, WORDS, () => "")).toBe(away.summary);
    const item = parseNeedsYouItem(away);
    render(
      <NeedsProvider initial={[{ type: "item", key: `auto_replies_paused-${U}`, at: away.at, item: { ...item, href: CHATS } } as never]} waiting={1}>
        <NeedsYou words={WORDS} role="owner" actions={fakeActions()} now={NOW} lang="en" />
      </NeedsProvider>,
    );
    const row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(row).toHaveTextContent("The away message is paused");
    expect(row).not.toHaveTextContent(/Automatic replies are paused|undefined|today\./);
    expect(within(row).getByRole("link", { name: "Open chats" })).toHaveAttribute("href", CHATS);
  });

  it("says it and has one button, to the chats", () => {
    const card = classic({ kind: "auto_replies_paused", customer: "WhatsApp", city: null, agent: "followup_desk", summary: SUMMARY, amount_paise: null, target: { type: "whatsapp", id: U }, href: CHATS });
    render(
      <NeedsProvider initial={[{ ...card, key: `auto_replies_paused-${U}` }]} waiting={1}>
        <NeedsYou words={WORDS} role="owner" actions={fakeActions()} now={NOW} lang="en" />
      </NeedsProvider>,
    );
    const row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(row).toHaveTextContent("Automatic replies are paused");
    expect(row).toHaveTextContent("You can answer your customers yourself");
    expect(within(row).getByRole("link", { name: "Open chats" })).toHaveAttribute("href", CHATS);
    expect(row).not.toHaveTextContent(/undefined|today\./);
  });
});
