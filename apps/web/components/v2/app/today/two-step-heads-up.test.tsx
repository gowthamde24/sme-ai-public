import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
vi.mock("../visits/LazySlotPicker", async () => ({ SlotPicker: (await import("../visits/SlotPicker")).SlotPicker }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { dismissTwoStepHeadsUp, parseNeedsYouItem, parseToday } from "@/lib/api/today";
import { needsSentence } from "@/lib/today-needs-sentence";

import { NeedsYou } from "./NeedsYou";
import { NeedsProvider } from "./needs-store";
import { NOW, U, WORDS, classic, fakeActions } from "./today-test-kit";

const SENTENCE = "Protect your account: turn on two-step sign-in. Right now only your password protects it.";
// C1 #1357 (docs/contracts/today-summary.md, two_step_off): the fixed words "Your account", ref two_step, target {type: "security", id: the workspace}
const API_ITEM = { kind: "two_step_off", id: U, customer: "Your account", city: null, agent: "followup_desk", summary: SENTENCE, at: "2026-12-10T03:12:00Z", amount_paise: null, ref: "two_step", target: { type: "security", id: U } };
const HREF = "/app/tenants/T/settings?section=security";
beforeEach(() => request.mockReset());
afterEach(cleanup);

function draw(role: "owner" | "admin", actions = fakeActions(), compact = false) {
  const card = classic({ kind: "two_step_off", customer: "Your account", city: null, agent: "followup_desk", summary: SENTENCE, amount_paise: null, target: { type: "security", id: U }, href: HREF });
  render(
    <NeedsProvider initial={[{ ...card, key: `two_step_off-${U}` }]} waiting={1}>
      <NeedsYou words={WORDS} role={role} actions={actions} now={NOW} lang="en" compact={compact} />
    </NeedsProvider>,
  );
  return actions;
}

describe("Needs you: the two-step sign-in heads-up (C1 #1357)", () => {
  it("reads the API's item: the kind, the new security target, the ref", () => {
    expect(parseNeedsYouItem(API_ITEM)).toMatchObject({ kind: "two_step_off", customer: "Your account", ref: "two_step", target: { type: "security", id: U } });
  });

  it("Today draws it as the kind it is (not a generic row), and a newer target type on it is still a row, never a failed Today", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const today = parseToday({ cards: { waiting: 1, money_held_paise: 0, orders_open: 0 }, needs_you: [API_ITEM, { ...API_ITEM, id: "66666666-6666-4666-8666-666666666666", target: { type: "somewhere_new", id: U } }], recent: [] });
    expect(today.needs_you.map((i) => i.kind)).toEqual(["two_step_off", "unknown_item"]);
    warn.mockRestore();
  });

  it("the card offers BOTH buttons: Turn on opens Settings > Security, Not now is a button", () => {
    draw("owner");
    const a = screen.getByRole("article", { name: /Your account/ });
    expect(within(a).getByText("Account safety")).toBeInTheDocument();
    expect(within(a).getByRole("link", { name: "Turn on" })).toHaveAttribute("href", HREF);
    expect(within(a).getByRole("button", { name: "Not now" })).toBeInTheDocument();
  });

  it("the short row (a desktop) offers both buttons too", () => {
    draw("owner", fakeActions(), true);
    const row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(within(row).getByRole("link", { name: "Turn on" })).toHaveAttribute("href", HREF);
    expect(within(row).getByRole("button", { name: "Not now" })).toBeInTheDocument();
  });

  it("Not now asks the server once and the item leaves Today", async () => {
    const actions = draw("owner");
    fireEvent.click(screen.getByRole("button", { name: "Not now" }));
    await waitFor(() => expect(actions.twoStepLater).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.queryByRole("article", { name: /Your account/ })).toBeNull());
  });

  it("a refusal keeps the item and says why (no silent loss)", async () => {
    const actions = fakeActions({ twoStepLater: vi.fn(async () => ({ ok: false as const, error: "That did not go through. Try again." })) });
    draw("owner", actions);
    fireEvent.click(screen.getByRole("button", { name: "Not now" }));
    await waitFor(() => expect(actions.twoStepLater).toHaveBeenCalled());
    expect(await screen.findByText("That did not go through. Try again.")).toBeInTheDocument();
    expect(screen.getByRole("article", { name: /Your account/ })).toBeInTheDocument();
  });

  it("only the Owner is offered Not now (the API answers only the Owner)", () => {
    draw("admin");
    expect(screen.queryByRole("button", { name: "Not now" })).toBeNull();
    expect(screen.getByRole("link", { name: "Turn on" })).toHaveAttribute("href", HREF);
  });

  it("says the sentence in the person's language, from our words", () => {
    const te = { "today.ns.two_step": "మీ అకౌంట్‌ని కాపాడుకోండి" };
    expect(needsSentence({ kind: "two_step_off", ref: "two_step", amount_paise: null, summary: SENTENCE }, te, () => "")).toBe("మీ అకౌంట్‌ని కాపాడుకోండి");
    expect(needsSentence({ kind: "two_step_off", ref: "two_step", amount_paise: null, summary: SENTENCE }, {}, () => "")).toBeNull();
  });
});

describe("the dismissal call", () => {
  const T = "55555555-5555-4555-8555-555555555555";
  it("POSTs to /today/heads-up/two_step_off/dismiss with no body", async () => {
    request.mockResolvedValue({ kind: "two_step_off", until: "2027-01-09T00:00:00Z" });
    await dismissTwoStepHeadsUp("tok", T);
    expect(request).toHaveBeenCalledWith(`/v1/tenants/${T}/today/heads-up/two_step_off/dismiss`, "tok", { method: "POST" });
  });
  it("refuses a workspace id that is not a uuid before anything is sent", async () => {
    await expect(dismissTwoStepHeadsUp("tok", "../x")).rejects.toThrow();
    expect(request).not.toHaveBeenCalled();
  });
});
