import { cleanup, render, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
vi.mock("../visits/LazySlotPicker", async () => ({ SlotPicker: (await import("../visits/SlotPicker")).SlotPicker }));

import { parseNeedsYouItem, parseToday } from "@/lib/api/today";
import { needsSentence } from "@/lib/today-needs-sentence";
import { targetPaths } from "@/app/app/tenants/[tenantId]/target-path";

import { NeedsYou } from "./NeedsYou";
import { NeedsProvider } from "./needs-store";
import { NOW, U, WORDS, classic, fakeActions } from "./today-test-kit";

// C1's docs/contracts/support-visit-requests.md: kind support_asks, customer "Stack19 support", ref "", target {type: "support_access", id: the workspace}
const SUMMARY = "Stack19 support asks to look at your account to help you. Open Settings, Privacy, Support visits to allow it (for 30 minutes) or say not now.";
const API_ITEM = { kind: "support_asks", id: U, customer: "Stack19 support", city: null, agent: "followup_desk", summary: SUMMARY, at: "2026-12-16T03:12:00Z", amount_paise: null, ref: "", target: { type: "support_access", id: U } };
const HREF = `/app/tenants/${U}/settings/all?section=privacy#support-visits`; // the card is drawn only in the Privacy section
afterEach(cleanup);

describe("Needs you: support asks to look at the account (C1's support-visit-requests)", () => {
  it("reads the API's item with the new support_access target, and Today keeps it as its own kind", () => {
    expect(parseNeedsYouItem(API_ITEM)).toMatchObject({ kind: "support_asks", target: { type: "support_access", id: U } });
    const today = parseToday({ cards: { waiting: 1, money_held_paise: 0, orders_open: 0 }, needs_you: [API_ITEM], recent: [] });
    expect(today.needs_you.map((i) => i.kind)).toEqual(["support_asks"]);
  });

  it("Open goes to Settings > Privacy > Support visits", async () => {
    const path = await targetPaths("token", U, [{ type: "support_access", id: U }]);
    expect(path({ type: "support_access", id: U })).toBe(HREF);
  });

  it("the card says it in our own words (the brand from one place) and its one button opens Support visits", () => {
    const card = classic({ kind: "support_asks", customer: "Stack19 support", city: null, agent: "followup_desk", summary: SUMMARY, amount_paise: null, target: { type: "support_access", id: U }, href: HREF });
    render(
      <NeedsProvider initial={[{ ...card, key: `support_asks-${U}` }]} waiting={1}>
        <NeedsYou words={WORDS} role="owner" actions={fakeActions()} now={NOW} lang="en" />
      </NeedsProvider>,
    );
    const a = document.querySelector("[data-needs-row]") as HTMLElement; // one item: the short row
    expect(a).toHaveTextContent("Stack19 support");
    expect(within(a).getByText("Support visit")).toBeInTheDocument();
    expect(within(a).getByRole("link", { name: "Open" })).toHaveAttribute("href", HREF);
    expect(needsSentence({ kind: "support_asks", ref: "", summary: SUMMARY } as never, WORDS, () => "")).toBe("Stack19 support asks to look at your account to help you. Allow it for 30 minutes, or say not now.");
  });
});
