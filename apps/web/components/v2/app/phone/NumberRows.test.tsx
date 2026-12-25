import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import type { OwnNumber } from "@/lib/phone-picker/types";

import { NumberRows } from "./NumberRows";

const words = wordsFor("en", ["nrow.", "phn.calls", "pick.type.short."]);
const row = (number: string, over: Partial<OwnNumber> = {}): OwnNumber => ({ number, display: `+91 ${number.slice(3, 8)} ${number.slice(8)}`, type: "mobile", state: "calls_on", label: null, ...over });

describe("Your numbers: one row per number (C1's PR 1b, 18 Dec 2026)", () => {
  it("lists every number with where it stands and its rent a month from the credits", () => {
    const { container } = render(
      <NumberRows words={words} locale="en-IN" fallbackPrice="₹499" addHref="/p?add=1" numbers={[row("+919429492465", { monthlyPricePaise: 49900, paidUntil: "2027-01-18T00:00:00+05:30" }), row("+919429492466", { state: "getting_ready", readyHint: "activation_pending" })]} />,
    );
    const rows = [...container.querySelectorAll("li")];
    expect(rows).toHaveLength(2);
    expect(rows[0].querySelector('[data-part="row-state"]')?.textContent).toBe("On. Your assistant answers.");
    expect(rows[0].querySelector('[data-part="row-rent"]')?.textContent).toBe("₹499 a month from your credits · Renews on 18 January 2027");
    expect(rows[1].querySelector('[data-part="row-state"]')?.textContent).toContain("The phone network is switching it on");
    // no paid-until date from the API yet: no "renews on" line
    expect(rows[1].querySelector('[data-part="row-rent"]')?.textContent).toBe("₹499 a month from your credits");
    expect(container.querySelector('[data-part="add-number"]')?.getAttribute("href")).toBe("/p?add=1");
  });

  it("a number our support stopped renewing says until when it stays on, and never 'a month from your credits' or 'Renews on' (C1's PR-3)", () => {
    const { container } = render(
      <NumberRows words={words} locale="en-IN" fallbackPrice="₹499" addHref={null} numbers={[row("+919429492465", { monthlyPricePaise: 49900, paidUntil: "2027-01-18T00:00:00+05:30", renews: false }), row("+919429492466", { renews: false })]} />,
    );
    const rows = [...container.querySelectorAll("li")];
    expect(rows[0].querySelector('[data-part="row-renew-stopped"]')?.textContent).toBe("Renewal stopped. It stays on until 18 January 2027 and is not charged again.");
    expect(rows[0].querySelector('[data-part="row-rent"]')).toBeNull();
    expect(rows[0].textContent).not.toMatch(/Renews on|a month from your credits/);
    expect(rows[1].querySelector('[data-part="row-renew-stopped"]')?.textContent).toBe("Renewal stopped. It is not charged again.");
  });

  it("never says ready for a number that is getting ready", () => {
    const { container } = render(<NumberRows words={words} locale="en-IN" fallbackPrice="₹499" addHref={null} numbers={[row("+919429492465", { state: "getting_ready" })]} />);
    expect(container.textContent).not.toMatch(/is ready|Your assistant answers/);
    expect(container.querySelector('[data-part="add-number"]')).toBeNull();
  });

  it("says who answers when it is not the main assistant, and that nobody does while the business is paused; a number that is not on keeps its own words", () => {
    const state = (answer: { key: string; name?: string } | null, proven?: boolean) => {
      const { container, unmount } = render(<NumberRows words={words} locale="en-IN" fallbackPrice="₹499" addHref={null} proven={proven} answer={() => answer} numbers={[row("+919429492465"), row("+919429492466", { state: "calls_off" })]} />);
      const said = [...container.querySelectorAll('[data-part="row-state"]')].map((x) => x.textContent);
      unmount();
      return said;
    };
    const off = "Off. Calls are not answered yet.";
    expect(state({ key: "phn.calls.on.by.m", name: "Arjun" })).toEqual(["On. Arjun answers.", off]);
    expect(state({ key: "phn.calls.on.by.m", name: "Arjun" }, false)).toEqual(["On. Checking it with a first call.", off]);
    expect(state({ key: "phn.calls.paused" }, false)).toEqual(["Your assistant is paused. Nobody answers now.", off]);
    expect(state(null)).toEqual(["On. Your assistant answers.", off]);
  });

  it("draws nothing when there is no number", () => {
    const { container } = render(<NumberRows words={words} locale="en-IN" fallbackPrice="₹499" addHref="/p?add=1" numbers={[]} />);
    expect(container.innerHTML).toBe("");
  });
});
