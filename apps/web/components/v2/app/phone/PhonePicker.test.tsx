import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { ClaimResult, OwnNumber, SearchResult } from "@/lib/phone-picker/types";

import { PhonePicker } from "./PhonePicker";

const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => /^(pick\.|phn\.kyc\.|lsrc\.cop)/.test(k)));
const N = (n: string) => ({ number: n, display: `+91 ${n.slice(3, 8)} ${n.slice(8)}`, type: "mobile" as const });
const LIST: SearchResult = { ok: true, numbers: [N("+919429492465"), N("+919429492466")], page: 1, more: false };
const MINE = (state: OwnNumber["state"]): OwnNumber => ({ ...N("+919429492465"), state, label: null });
const actions = (over: Partial<{ search: SearchResult; claim: ClaimResult; poll: OwnNumber | null }> = {}) => ({
  search: vi.fn(async () => over.search ?? LIST),
  claim: vi.fn(async () => over.claim ?? { ok: true as const, number: MINE("getting_ready") }),
  poll: vi.fn(async () => over.poll ?? null),
});
afterEach(cleanup);

describe("a number that waits for the business to be verified (kyc_pending)", () => {
  it("shows the neutral notice with the Verify link, hides the forwarding steps and keeps asking until it is active", async () => {
    const a = actions({ poll: MINE("ready") });
    vi.useFakeTimers();
    render(<PhonePicker words={WORDS} actions={a} own={MINE("kyc_pending")} canEdit verifyHref="/v?verify=1" />);
    expect(screen.getByRole("status")).toHaveTextContent("Your number is not active until your business is verified.");
    expect(screen.getByRole("link", { name: "Verify now." })).toHaveAttribute("href", "/v?verify=1");
    expect(document.querySelector('[data-part="forwarding"]')).toBeNull();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(a.poll).toHaveBeenCalled();
    vi.useRealTimers();
    await waitFor(() => expect(document.querySelector('[data-part="forwarding"]')).not.toBeNull());
    expect(screen.queryByRole("link", { name: "Verify now." })).toBeNull();
  });
});

describe("the number picker", () => {
  it("is three plain steps; step 1 is open, the others one grey line, and there is no price anywhere", () => {
    const { container } = render(<PhonePicker words={WORDS} actions={actions()} own={null} canEdit />);
    expect([...container.querySelectorAll("[data-step]")].map((e) => e.getAttribute("data-state-of"))).toEqual(["now", "off", "off"]);
    expect(container.textContent).not.toMatch(/₹|Rs\.?\s?\d|price/i);
    expect(screen.getByRole("button", { name: "Use this number" })).toBeDisabled();
    expect(screen.getByRole("tab", { name: "Mobile" })).toHaveAttribute("aria-selected", "true");
  });

  it("lists the numbers at once as +91 XXXXX XXXXX radio rows, nothing picked until you pick, and claims it with ONE button", async () => {
    const a = actions();
    render(<PhonePicker words={WORDS} actions={a} own={null} canEdit />);
    await screen.findByText("+91 94294 92465");
    expect(a.search).toHaveBeenCalledWith("mobile", "", 1);
    expect(screen.getAllByRole("radio")).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Use this number" })).toBeDisabled();
    fireEvent.click(screen.getAllByRole("radio")[1]);
    expect(screen.getAllByRole("radio")[1]).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Use this number" }));
    await waitFor(() => expect(a.claim).toHaveBeenCalledWith("+919429492466", "mobile"));
    await screen.findByText(/We are setting up .*We tell you when it works\./);
    expect(document.querySelector('[data-part="my-number"]')).toHaveTextContent("+91 94294 92465");
  });

  it("says so in plain words when no number matches, and when the picker is off for the plan", async () => {
    const none = actions({ search: { ok: true, numbers: [], page: 1, more: false } });
    const { unmount } = render(<PhonePicker words={WORDS} actions={none} own={null} canEdit />);
    await screen.findByText("No numbers are available right now. Please try again in a little while."); // an empty list is no stock (owner, 15 Dec 2026)
    unmount();
    const plan = actions({ search: { ok: false, error: "unavailable", reason: "not_on_plan" } });
    render(<PhonePicker words={WORDS} actions={plan} own={null} canEdit />);
    await screen.findByText("You have reached the number limit for this business. Write to us if you need more.");
  });

  it("a number someone just took: the sentence, and the list is asked again", async () => {
    const a = actions({ claim: { ok: false, error: "taken" } });
    render(<PhonePicker words={WORDS} actions={a} own={null} canEdit />);
    await screen.findByText("+91 94294 92465");
    fireEvent.click(screen.getAllByRole("radio")[0]);
    fireEvent.click(screen.getByRole("button", { name: "Use this number" }));
    await screen.findByText("Someone just took that number. Pick another one from the list.");
    await waitFor(() => expect(a.search).toHaveBeenCalledTimes(2));
  });

  it("once the number is ready, step 3 shows the code for the phone company (Jio: where to look, no made-up code)", async () => {
    render(<PhonePicker words={WORDS} actions={actions()} own={MINE("ready")} canEdit />);
    expect(document.querySelector('[data-part="code-on"]')).toHaveTextContent("**61*+919429492465#");
    fireEvent.change(screen.getByLabelText("Your phone company"), { target: { value: "jio" } });
    expect(document.querySelector('[data-part="code-on"]')).toBeNull();
    expect(document.querySelector('[data-part="code-none"]')).not.toBeNull();
  });

  it("an admin can look but not claim", () => {
    render(<PhonePicker words={WORDS} actions={actions()} own={null} canEdit={false} />);
    expect(screen.queryByRole("button", { name: "Use this number" })).toBeNull();
    expect(screen.getByText("Only the owner can pick the number.")).toBeInTheDocument();
  });
});

describe("a number that is bought but not proven yet (C1, 18 Dec 2026: numbers finish by themselves)", () => {
  const line = () => document.querySelector('[data-part="ready-line"]')?.textContent ?? "";

  it("while the phone network switches it on: hours, not a minute; how to test it; never 'ready'", async () => {
    const a = actions();
    vi.useFakeTimers();
    render(<PhonePicker words={WORDS} actions={a} own={{ ...MINE("getting_ready"), readyHint: "activation_pending" }} canEdit />);
    expect(line()).toContain("The phone network is switching it on, which can take a few hours.");
    expect(line()).toContain("calling it from your own phone");
    expect(line()).not.toMatch(/is ready|a minute/);
    expect(screen.queryByText(/It is ready in a minute/)).toBeNull();
    // it asks again slowly (every 30 seconds), not every 3
    await vi.advanceTimersByTimeAsync(3000);
    expect(a.poll).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(27_000);
    expect(a.poll).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
  });

  it("when our team is looking at it: nothing for the owner to do", () => {
    render(<PhonePicker words={WORDS} actions={actions()} own={{ ...MINE("getting_ready"), readyHint: "we_are_on_it" }} canEdit />);
    expect(line()).toBe("We are looking at +91 94294 92465. You do not need to do anything.");
  });

  it("while it waits for the verification it is the owner's number, not 'ready'", () => {
    render(<PhonePicker words={WORDS} actions={actions()} own={MINE("kyc_pending")} canEdit verifyHref="/v?verify=1" />);
    expect(line()).toBe("+91 94294 92465 is yours. It starts working after your business is verified.");
  });
});

describe("Add another number (C1's PR 1b, 18 Dec 2026)", () => {
  it("says the price before the button, and too few credits is one sentence with Add credits", async () => {
    const a = actions({ claim: { ok: false, error: "credits" } });
    render(<PhonePicker words={WORDS} actions={a} own={null} canEdit charge="₹499 a month from your credits. The first month is taken as soon as you take the number." creditsHref="/billing" />);
    expect(document.querySelector('[data-part="add-charge"]')?.textContent).toContain("₹499 a month from your credits.");
    await screen.findByText("+91 94294 92465");
    fireEvent.click(screen.getAllByRole("radio")[0]);
    fireEvent.click(screen.getByRole("button", { name: "Use this number" }));
    const error = await waitFor(() => {
      const e = document.querySelector('[data-part="pick-error"]');
      expect(e).not.toBeNull();
      return e as HTMLElement;
    });
    expect(error.getAttribute("data-error")).toBe("credits");
    expect(error.textContent).toContain("There are not enough credits for another number");
    expect(error.querySelector('[data-part="add-credits"]')?.getAttribute("href")).toBe("/billing");
  });

  it("the number limit is one plain sentence: tell us", async () => {
    render(<PhonePicker words={WORDS} actions={actions({ search: { ok: false, error: "unavailable", reason: "not_on_plan" } })} own={null} canEdit />);
    expect(await screen.findByText("You have reached the number limit for this business. Write to us if you need more.")).toBeInTheDocument();
  });

  it("waits for the number it just took, not the business's first number", async () => {
    const a = actions();
    vi.useFakeTimers();
    render(<PhonePicker words={WORDS} actions={a} own={MINE("getting_ready")} canEdit />);
    await vi.advanceTimersByTimeAsync(3000);
    expect(a.poll).toHaveBeenCalledWith("+919429492465");
    vi.useRealTimers();
  });
});

describe("a finished setup (owner, 23 Dec 2026)", () => {
  const fold = () => document.querySelector('[data-part="setup-done"]') as HTMLDetailsElement | null;
  it("calls on: the finished steps are one closed line, 'Your number is on'; the business number part stays open outside it", () => {
    render(<PhonePicker words={WORDS} actions={actions()} own={MINE("calls_on")} canEdit />);
    expect(fold()?.open).toBe(false);
    expect(fold()?.querySelector("summary")?.textContent).toBe("Your number is on");
    expect(screen.queryByText("We switch it on for you")).toBeNull();
    expect(fold()?.contains(document.querySelector('[data-part="my-number"]'))).toBe(true);
    const shop = document.querySelector('[data-part="forward-card"]') as HTMLElement;
    expect(shop.closest("details")).toBeNull();
    expect(shop.textContent).toContain("Keep your business number too");
    expect(shop.querySelector('[data-part="code-on"]')).not.toBeNull();
  });
  it("calls off: never says the number is on", () => {
    render(<PhonePicker words={WORDS} actions={actions()} own={MINE("calls_off")} canEdit />);
    expect(fold()?.querySelector("summary")?.textContent).toBe("Setup is finished");
    expect(document.body.textContent).not.toContain("Your number is on");
  });
  it.each([["getting ready", MINE("getting_ready")], ["waiting for the business check", MINE("kyc_pending")], ["the API says no real calls yet", { ...MINE("calls_on"), takesRealCalls: false }]])("%s: the three steps as before", (_n, own) => {
    render(<PhonePicker words={WORDS} actions={actions()} own={own} canEdit />);
    expect(fold()).toBeNull();
    expect(document.querySelectorAll("[data-step]")).toHaveLength(3);
    expect(screen.getByText("We switch it on for you")).toBeInTheDocument();
  });
  it("a number just taken on this page (not in the list under it yet) is not folded away", async () => {
    render(<PhonePicker words={WORDS} actions={actions({ claim: { ok: true, number: MINE("calls_on") } })} own={null} canEdit />);
    await screen.findByText("+91 94294 92465");
    fireEvent.click(screen.getAllByRole("radio")[0]);
    fireEvent.click(screen.getByRole("button", { name: "Use this number" }));
    await screen.findByText("Your number is on");
    expect(fold()).toBeNull();
    expect(document.querySelector('[data-part="my-number"]')).not.toBeNull();
  });
});
