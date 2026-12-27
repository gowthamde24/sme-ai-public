import { cleanup, fireEvent, render, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
vi.mock("../visits/LazySlotPicker", async () => ({ SlotPicker: (await import("../visits/SlotPicker")).SlotPicker }));

import { parseVisitChanges } from "@/lib/api/visit-changes";

import { NeedsYou } from "./NeedsYou";
import { NeedsProvider } from "./needs-store";
import { NOW, U, WORDS, classic, fakeActions } from "./today-test-kit";

// C1's docs/contracts/call-visit-changes.md: kind visit_change_requested, target {type: "phone_call", id: the call}; GET /visit-changes tells the wish and whether it was clear on the call
const REQ = "44444444-4444-4444-8444-444444444441";
const CALL = "55555555-5555-4555-8555-555555555551";
const SUMMARY = "Asha wants to move the visit from Mon 28 Dec, 11:00 to Tue 29 Dec, 16:00.";
const card = (visitChange?: { wish: "move" | "cancel"; clear: boolean }) =>
  classic({ kind: "visit_change_requested", id: REQ, customer: "Asha", city: null, agent: "followup_desk", summary: SUMMARY, amount_paise: null, target: { type: "phone_call", id: CALL }, href: `/app/tenants/${U}/calls/${CALL}`, ...(visitChange ? { visitChange } : {}) } as never);
const show = (visitChange: { wish: "move" | "cancel"; clear: boolean } | undefined, actions = fakeActions(), role: "owner" | "sales" | "viewer" = "owner") =>
  render(
    <NeedsProvider initial={[{ ...card(visitChange), key: `visit_change_requested-${REQ}` }]} waiting={1}>
      <NeedsYou words={WORDS} role={role} actions={actions} now={NOW} lang="en" />
    </NeedsProvider>,
  );
afterEach(cleanup);

describe("a caller asked to move or cancel a visit (C1, 27 Dec 2026)", () => {
  it("reads the list of requests; a route that gave something else gives nothing", () => {
    expect(parseVisitChanges({ items: [{ id: REQ, wish: "move", clear: true, status: "open" }, { id: "not-a-uuid", wish: "move" }, { id: REQ, wish: "other" }] })).toEqual([{ id: REQ, wish: "move", clear: true, open: true }]);
    expect(parseVisitChanges(null)).toEqual([]);
    expect(parseVisitChanges({ detail: "Not Found" })).toEqual([]);
  });
  it("a clear wish to move: ONE main button 'Move the visit' and a quieter 'Leave it'; the buttons decide through the API", async () => {
    const visitChange = vi.fn(async () => ({ ok: true as const, message: "Done." }));
    show({ wish: "move", clear: true }, fakeActions({ visitChange }));
    const row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(row).toHaveTextContent("Asha");
    const accept = within(row).getByRole("button", { name: "Move the visit" });
    const leave = within(row).getByRole("button", { name: "Leave it" });
    expect(accept.className).toMatch(/bg-brand/);
    expect(leave.className).not.toMatch(/bg-brand/);
    fireEvent.click(accept);
    await vi.waitFor(() => expect(visitChange).toHaveBeenCalledWith(REQ, "accept"));
  });
  it("a cancel says 'Cancel the visit'; Leave it declines", async () => {
    const visitChange = vi.fn(async () => ({ ok: true as const, message: "Done." }));
    show({ wish: "cancel", clear: true }, fakeActions({ visitChange }));
    const row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(within(row).getByRole("button", { name: "Cancel the visit" })).toBeInTheDocument();
    fireEvent.click(within(row).getByRole("button", { name: "Leave it" }));
    await vi.waitFor(() => expect(visitChange).toHaveBeenCalledWith(REQ, "decline"));
  });
  it("when it was not clear on the call, the call comes first; the decision stays as the quieter button", () => {
    show({ wish: "move", clear: false });
    const row = document.querySelector("[data-needs-row]") as HTMLElement;
    const buttons = [...row.querySelectorAll("a[data-needs='vc-call'], button[data-needs^='vc-']")];
    expect(buttons.map((b) => b.getAttribute("data-needs"))).toEqual(["vc-call", "vc-accept", "vc-leave"]);
    expect(within(row).getByRole("link", { name: "Open call" })).toHaveAttribute("href", `/app/tenants/${U}/calls/${CALL}`);
    expect(row.querySelector("[data-needs='vc-accept']")?.className).not.toMatch(/bg-brand/);
  });
  it("with no answer from the list (the route is not there or the switch is off) there is no decision button and no error: the row only opens the call; a Viewer gets none either", () => {
    show(undefined);
    let row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(within(row).queryByRole("button", { name: /Move the visit|Cancel the visit|Leave it/ })).toBeNull();
    expect(within(row).getByRole("link", { name: "Open call" })).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/error|could not/i);
    cleanup();
    show({ wish: "move", clear: true }, fakeActions(), "viewer");
    row = document.querySelector("[data-needs-row]") as HTMLElement;
    expect(within(row).queryByRole("button", { name: "Move the visit" })).toBeNull();
  });
});
