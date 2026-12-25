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

  it("names another AI employee that answers, and says nobody does while the business is paused", () => {
    const said = (key: string, name?: string) => {
      const { container, unmount } = render(<PhoneNumberSimple words={words} own={own} answer={() => ({ key, name })} />);
      const text = container.querySelector('[data-part="calls-state"]')?.textContent;
      unmount();
      return text;
    };
    expect(said("phn.calls.on.by.m", "Arjun")).toBe("On. Arjun answers.");
    expect(said("phn.calls.paused")).toBe("Your assistant is paused. Nobody answers now.");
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

describe("PhoneNumberSimple while a number is getting ready (C1, 18 Dec 2026)", () => {
  const state = (c: HTMLElement) => c.querySelector('[data-part="calls-state"]');

  it("says the phone network can take a few hours, never 'about a minute'", () => {
    const { container } = render(<PhoneNumberSimple words={words} own={{ ...own, state: "getting_ready", readyHint: "activation_pending" }} />);
    expect(state(container)?.textContent).toBe("Getting ready. The phone network is switching it on, this can take a few hours. We tell you when it works.");
    expect(state(container)?.getAttribute("data-hint")).toBe("activation_pending");
  });

  it("when our team is on it: nothing to do", () => {
    const { container } = render(<PhoneNumberSimple words={words} own={{ ...own, state: "getting_ready", readyHint: "we_are_on_it" }} />);
    expect(state(container)?.textContent).toBe("We are looking at your number. You do not need to do anything.");
  });

  it("without a reason: getting ready, and we tell you when it works", () => {
    const { container } = render(<PhoneNumberSimple words={words} own={{ ...own, state: "getting_ready" }} />);
    expect(state(container)?.textContent).toBe("Getting ready. We tell you when it works.");
    expect(screen.queryByText(/minute/)).toBeNull();
  });
});
