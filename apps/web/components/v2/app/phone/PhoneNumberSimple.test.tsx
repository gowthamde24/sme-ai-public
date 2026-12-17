import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PhoneNumberSimple } from "./PhoneNumberSimple";
import { wordsFor } from "@/i18n/app-words";

const words = wordsFor("en", ["phn.", "pick.type.short."]);
const own = { number: "+919429492464", display: "+91 94294 92464", type: "mobile" as const, state: "calls_on" as const, label: null };

describe("PhoneNumberSimple", () => {
  it("draws the shop's line with its number and calls on", () => {
    const { container } = render(<PhoneNumberSimple words={words} own={own} />);
    expect(container.querySelector('[data-part="my-number"]')?.textContent).toBe("+91 94294 92464");
    expect(container.querySelector('[data-part="calls-state"]')?.getAttribute("data-calls")).toBe("on");
  });

  it("says 'No phone number for calls yet' only when there is none", () => {
    render(<PhoneNumberSimple words={words} own={null} />);
    expect(screen.getByText("No phone number for calls yet")).toBeTruthy();
  });

  it("does NOT say 'No phone number for calls yet' when the number could not be read", () => {
    const { container } = render(<PhoneNumberSimple words={words} own={null} unread />);
    expect(screen.queryByText("No phone number for calls yet")).toBeNull();
    expect(container.querySelector('[data-part="phone-unread"]')?.textContent).toContain("could not read your number");
  });
});
