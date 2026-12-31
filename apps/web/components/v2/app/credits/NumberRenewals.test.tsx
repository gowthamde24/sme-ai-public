import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { PlannedNumber } from "@/lib/phone-picker/renewal";

import { NumberRenewals } from "./NumberRenewals";

const WORDS: Record<string, string> = {
  "ren.billing.title": "Your numbers", "ren.renews": "Renews on {date} · {rent} from your credits", "ren.ends": "Ends on {date}. It answers calls until then.", "ren.held": "Held.", "ren.held.until": "Held until {date}.", "ren.released": "Released.",
  "ren.paidUntil": "Paid until {date}", "ren.now": "Renew now", "ren.stop": "Stop renewing", "ren.stop.warn": "It keeps answering until {date}, then it is released.", "ren.keep": "Keep this number", "ren.keep.renewing": "Keep renewing",
  "ren.err.credits": "Add credits first.", "ren.err.down": "Did not go through.", "pick.err.stepup": "Second factor.", "pick.err.forbidden": "Only the Owner.",
};
const N = (over: Partial<PlannedNumber> = {}): PlannedNumber => ({ id: "00000000-0000-4000-8000-0000000000a1", number: "+914071234567", display: "040 7123 4567", type: "landline", lifecycle: "active", renewal: "on", renewsOn: "2027-01-15", endsOn: null, rentText: "₹499", state: "active", paidUntil: "2027-01-14", releaseOn: null, ...over });
const draw = (numbers: PlannedNumber[], renewNow: ((id: string) => Promise<never>) | null = vi.fn() as never, renew: unknown = vi.fn()) => render(<NumberRenewals words={WORDS} locale="en-IN" numbers={numbers} renew={renew as never} renewNow={renewNow as never} />);

describe("Your numbers on Billing", () => {
  it("shows the renewal day, the price and the paid-until day, with Stop renewing for a healthy number and no Renew now", () => {
    draw([N()]);
    const box = document.querySelector("[data-part=number-renewals]") as HTMLElement;
    expect(box).toHaveTextContent("Renews on 15 January 2027 · ₹499 from your credits");
    expect(box).toHaveTextContent("Paid until 14 January 2027");
    expect(screen.getByRole("button", { name: "Stop renewing" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Renew now" })).toBeNull();
  });
  it("a number due soon has Renew now; credits short says so and changes nothing", async () => {
    const renewNow = vi.fn(async () => ({ ok: false, error: "credits" }));
    draw([N({ state: "due_soon" })], renewNow as never);
    fireEvent.click(screen.getByRole("button", { name: "Renew now" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Add credits first.");
    expect(renewNow).toHaveBeenCalledWith("00000000-0000-4000-8000-0000000000a1");
  });
  it("a held number says its last day and has Renew now; an ending one has Keep this number; a released one is not listed", () => {
    draw([N({ id: "00000000-0000-4000-8000-0000000000b1", lifecycle: "held", state: "held", releaseOn: "2027-01-31" }), N({ id: "00000000-0000-4000-8000-0000000000b2", lifecycle: "ending", renewal: "off", endsOn: "2027-01-14" }), N({ id: "00000000-0000-4000-8000-0000000000b3", lifecycle: "released" })]);
    expect(screen.getByText("Held until 31 January 2027.")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Renew now" })).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Keep this number" })).toBeInTheDocument();
    expect(screen.queryByText("Released.")).toBeNull();
  });
  it("Stop renewing explains first: it works until the paid day, then it is released", async () => {
    const renew = vi.fn(async () => ({ ok: true }));
    draw([N()], null, renew);
    fireEvent.click(screen.getByRole("button", { name: "Stop renewing" }));
    expect(screen.getByText(/It keeps answering until 14 January 2027, then it is released\./)).toBeInTheDocument();
    expect(renew).not.toHaveBeenCalled();
    fireEvent.click(within(document.body).getAllByRole("button", { name: "Stop renewing" }).pop() as HTMLElement);
    await waitFor(() => expect(renew).toHaveBeenCalledWith("00000000-0000-4000-8000-0000000000a1", false));
  });
  it("draws nothing for a business with no number", () => {
    draw([]);
    expect(screen.queryByText("Your numbers")).toBeNull();
  });
});
