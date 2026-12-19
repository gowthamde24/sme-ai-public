import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
vi.mock("../visits/LazySlotPicker", async () => ({ SlotPicker: (await import("../visits/SlotPicker")).SlotPicker }));

import { appDict } from "@/i18n/app";
import { parseNeedsYouItem, parseToday } from "@/lib/api/today";
import { needsSentence } from "@/lib/today-needs-sentence";

import { NeedsYou } from "./NeedsYou";
import { NeedsProvider } from "./needs-store";
import { NOW, U, WORDS, classic, fakeActions } from "./today-test-kit";

// C1's migration 989000: a workspace with a number but no price list; the API sends English words and the target {type: "price_list"}
const API_ITEM = { kind: "phone_needs_prices", id: U, customer: "Phone assistant", city: null, agent: "followup_desk", summary: "Add your prices so the phone assistant can answer them.", at: "2026-12-19T03:12:00Z", amount_paise: null, ref: "price_list", target: { type: "price_list", id: U } };
afterEach(cleanup);

describe("Needs you: the phone assistant has no prices (C1's phone_needs_prices)", () => {
  it("is read as its own kind, not the generic 'Needs a look' row", () => {
    expect(parseNeedsYouItem(API_ITEM)).toMatchObject({ kind: "phone_needs_prices", target: { type: "price_list" } });
    const today = parseToday({ cards: { waiting: 1, money_held_paise: 0, orders_open: 0 }, needs_you: [API_ITEM], recent: [] });
    expect(today.needs_you.map((i) => i.kind)).toEqual(["phone_needs_prices"]);
  });

  it("the card says Prices / Add prices and names the phone assistant in the person's words", () => {
    const card = classic({ kind: "phone_needs_prices", customer: "Phone assistant", city: null, agent: "followup_desk", summary: API_ITEM.summary, amount_paise: null, target: { type: "price_list", id: U }, href: "/app/tenants/T/price-list" });
    render(
      <NeedsProvider initial={[{ ...card, key: `phone_needs_prices-${U}` }]} waiting={1}>
        <NeedsYou words={WORDS} role="owner" actions={fakeActions()} now={NOW} lang="en" compact={false} />
      </NeedsProvider>,
    );
    const a = screen.getByRole("article", { name: /Phone assistant/ });
    expect(within(a).getByText("Prices")).toBeInTheDocument();
    expect(within(a).getByRole("link", { name: "Add prices" })).toHaveAttribute("href", "/app/tenants/T/price-list");
    expect(a.textContent).not.toMatch(/Needs a look/);
  });

  it("every language has the card's words and its sentence", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const w = appDict(lang) as Record<string, string>;
      for (const k of ["today.kind.prices", "today.kind.prices.row", "today.step.prices", "today.step.prices.row", "today.cust.phone", "today.ns.prices"]) expect(w[k], `${lang} ${k}`).toBeTruthy();
      expect(needsSentence({ kind: "phone_needs_prices", ref: "price_list" } as never, w, () => "")).toBe(w["today.ns.prices"]);
    }
  });
});
