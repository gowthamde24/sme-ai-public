import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { wordsFor } from "@/i18n/app-words";

import { PhoneNumberSimple } from "./PhoneNumberSimple";

const words = wordsFor("en", ["phn."]);

describe("PhoneNumberSimple: no picker and no number to show (a number is a card: NumberCards, page.test.tsx)", () => {
  it("says 'No phone number for calls yet' only when there is none, with the way to ask us", () => {
    render(<PhoneNumberSimple words={words} />);
    expect(screen.getByText("No phone number for calls yet")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Ask us to set it up" }).getAttribute("href")).toMatch(/^mailto:/);
  });
  it("does NOT say 'No phone number for calls yet' when the number could not be read", () => {
    const { container } = render(<PhoneNumberSimple words={words} unread />);
    expect(screen.queryByText("No phone number for calls yet")).toBeNull();
    expect(container.querySelector('[data-part="phone-unread"]')?.textContent).toContain("could not read your number");
  });
});
