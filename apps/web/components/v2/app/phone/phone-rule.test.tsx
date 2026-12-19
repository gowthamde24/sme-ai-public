import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import type { OwnNumber } from "@/lib/phone-picker/types";

import { NumberRows } from "./NumberRows";
import { PhoneNumberSimple } from "./PhoneNumberSimple";

const rowWords = wordsFor("en", ["nrow.", "phn.calls", "pick.type.short."]);
const simpleWords = wordsFor("en", ["phn.", "pick.type.short."]);
const on: OwnNumber = { number: "+919429390517", display: "+91 94293 90517", type: "mobile", state: "calls_on", label: null };
afterEach(() => cleanup());

describe("ONE phone rule on the Phone numbers page (planner, 19 Dec 2026)", () => {
  it("calls on but not proven by a call: 'On. Checking it with a first call.'; proven or an older API: 'On. Your assistant answers.'", () => {
    const row = (proven?: boolean) => {
      const { container } = render(<NumberRows words={rowWords} locale="en-IN" fallbackPrice="₹499" addHref={null} numbers={[on]} {...(proven === undefined ? {} : { proven })} />);
      const text = container.querySelector('[data-part="row-state"]')?.textContent;
      cleanup();
      return text;
    };
    expect(row(false)).toBe("On. Checking it with a first call.");
    expect(row(true)).toBe("On. Your assistant answers.");
    expect(row()).toBe("On. Your assistant answers.");
  });
  it("the one-number page follows the same rule", () => {
    const { container } = render(<PhoneNumberSimple words={simpleWords} own={on} proven={false} />);
    expect(container.textContent).toContain("On. Checking it with a first call.");
    expect(container.textContent).not.toContain("Your assistant answers");
  });
});
