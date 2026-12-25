import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: nav.refresh }) }));

import { appDict } from "@/i18n/app";
import type { KycStatus, Reserve } from "@/lib/api/business-kyc";
import type { OwnNumber, SearchResult } from "@/lib/phone-picker/types";

import { PhoneBuy, prefillKey, type BuyActions, type BuyAnswer } from "./PhoneBuy";
import { VerifyBusiness, type VerifyActions } from "./VerifyBusiness";

/** Dead ends in the number verification found by reading the code (review, 25 Dec 2026): refusals that showed nothing, money given back never said (or "₹0 is held"), a Buy button that woke up after a purchase, a step drawn from an old status. */
const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("pick.")));
const STATUS = (over: Partial<KycStatus> = {}): KycStatus => ({ state: "created", accountType: "individual", step: null, steps: {}, missing: [], reason: null, ...over });
const OWN: OwnNumber = { number: "+919429492465", display: "+91 94294 92465", type: "mobile", state: "calls_off", label: null };
const HELD: Reserve = { state: "held", amountText: "₹499", priceText: "₹499", dueAt: "2027-01-07T00:00:00Z", amountPaise: 49900 };
const actionsFor = (over: Partial<VerifyActions> = {}): VerifyActions => ({
  status: vi.fn(async () => null),
  start: vi.fn(async () => ({ ok: true as const, data: STATUS() })),
  details: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "in_progress", step: "pan" }) })),
  pan: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "in_progress", step: "pan" }) })),
  gst: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "in_progress" }) })),
  aadhaar: vi.fn(async () => ({ ok: true as const, data: { url: "https://digilocker.example/x" } })),
  submit: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "submitted" }) })),
  cancel: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "not_started", accountType: null, reserve: { ...HELD, state: "refunded" } }) })),
  uploadUrl: "/up",
  ...over,
});
const draw = (status: KycStatus, a = actionsFor()) => render(<VerifyBusiness words={WORDS} status={status} own={OWN} canEdit actions={a} buyHref="/b?buy=1" />);

afterEach(cleanup);
beforeEach(() => {
  nav.refresh.mockClear();
  window.sessionStorage.clear();
});

describe("1. every refusal of Start or Stop is said", () => {
  it("Start refused: e-mail in use, the second code, the service down: one sentence each", async () => {
    for (const [error, reason, words] of [
      ["refused", "email_in_use", "That e-mail address is already used for another phone-service account."],
      ["step_up", undefined, "Sign in again with your second code"],
      ["down", undefined, "We could not reach the server just now."],
    ] as const) {
      const a = actionsFor({ start: vi.fn(async () => ({ ok: false as const, error, ...(reason ? { reason } : {}) })) });
      draw(STATUS({ state: "not_started", accountType: null }), a);
      fireEvent.click(screen.getByRole("button", { name: "Start verification" }));
      expect(await screen.findByRole("alert")).toHaveTextContent(words);
      cleanup();
    }
  });
  it("Stop refused: the sentence shows under the steps, the held money stays said", async () => {
    const a = actionsFor({ cancel: vi.fn(async () => ({ ok: false as const, error: "down" as const })) });
    draw(STATUS({ state: "in_progress", step: "pan", reserve: HELD }), a);
    fireEvent.click(screen.getByRole("button", { name: "Stop and get my credits back" }));
    fireEvent.click(await screen.findByRole("button", { name: "Yes, stop and give it back" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We could not reach the server just now.");
    expect(document.querySelector('[data-part="reserve"]')).toHaveTextContent("₹499 is held");
  });
});

describe("2. the money: given back is said, nothing held says nothing", () => {
  it("after Stop the page is at the start again and says ₹499 was given back", async () => {
    const a = actionsFor();
    draw(STATUS({ state: "in_progress", step: "pan", reserve: HELD }), a);
    fireEvent.click(screen.getByRole("button", { name: "Stop and get my credits back" }));
    fireEvent.click(await screen.findByRole("button", { name: "Yes, stop and give it back" }));
    await waitFor(() => expect(document.querySelector('[data-part="reserve"]')).toHaveTextContent("₹499 was given back to your balance."));
    expect(screen.getByRole("button", { name: "Start verification" })).toBeInTheDocument();
  });
  it("nothing held (a free shop): no money words, but Stop stays (words without credits) and calls cancel", async () => {
    const a = actionsFor({ cancel: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "not_started", accountType: null, holdPaise: 0, reserve: { state: "refunded", amountText: "₹0", priceText: "₹0", dueAt: null, amountPaise: 0 } }) })) });
    draw(STATUS({ state: "in_progress", step: "pan", holdPaise: 0, reserve: { state: "held", amountText: "₹0", priceText: "₹0", dueAt: null, amountPaise: 0 } }), a);
    expect(document.body.textContent).not.toMatch(/₹0|credits back|is held/);
    fireEvent.click(screen.getByRole("button", { name: "Stop and start again later" }));
    expect(await screen.findByText("This stops the verification. You can start again later.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Yes, stop" }));
    await waitFor(() => expect(a.cancel).toHaveBeenCalled());
    await screen.findByRole("button", { name: "Start verification" });
    expect(document.body.textContent).not.toMatch(/₹0|given back/);
  });
  it("before any Start nothing is said about money given back", () => {
    draw(STATUS({ state: "not_started", accountType: null, reserve: { ...HELD, state: "none" } }));
    expect(document.querySelector('[data-part="reserve"]')).toBeNull();
  });
});

const N = (n: string) => ({ number: n, display: `+91 ${n.slice(3, 8)} ${n.slice(8)}`, type: "mobile" as const });
const LIST: SearchResult = { ok: true, numbers: [N("+919429492465"), N("+919429492466")], page: 1, more: false };
const buyActions = (buy?: BuyAnswer) => ({ search: vi.fn(async () => LIST), buy: vi.fn(async () => buy ?? ({ ok: true, number: { number: "+919429492466", display: "+91 94294 92466" } } as BuyAnswer)) }) satisfies BuyActions;
const toStep3 = async (props: { kyc?: { status: KycStatus; actions: VerifyActions } | null; a?: BuyActions } = {}) => {
  render(<PhoneBuy words={WORDS} actions={props.a ?? buyActions()} canEdit email="asha@shop.in" verifyHref="/v?verify=1" kyc={props.kyc ?? null} />);
  await screen.findByText("+91 94294 92465");
  fireEvent.click(screen.getAllByRole("radio")[1]);
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Asha Rao" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
};

describe("5. the Buy button stays busy after a purchase that went through", () => {
  it("success: refresh is asked and the button stays off; a refusal wakes it up", async () => {
    const a = buyActions();
    await toStep3({ a });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    fireEvent.click(screen.getByRole("checkbox"));
    const confirm = screen.getByRole("button", { name: "Confirm and get this number" });
    fireEvent.click(confirm);
    await waitFor(() => expect(nav.refresh).toHaveBeenCalled());
    expect(confirm).toBeDisabled();
    cleanup();
    const b = buyActions({ ok: false, error: "down" } as BuyAnswer);
    await toStep3({ a: b });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Confirm and get this number" }));
    await waitFor(() => expect(b.buy).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByRole("button", { name: "Confirm and get this number" })).toBeEnabled());
  });
});

describe("6. the verification step reads the status when it opens", () => {
  it("Back then Continue: the step shows the account as it is now (created), not the page's old 'not started'", async () => {
    const actions = actionsFor({ status: vi.fn(async () => STATUS({ state: "created" })) });
    await toStep3({ kyc: { status: STATUS({ state: "not_started", accountType: null }), actions } });
    await waitFor(() => expect(actions.status).toHaveBeenCalled());
    expect(await screen.findByLabelText("Phone number")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Start verification" })).toBeNull();
  });
});

describe("review: Get a phone number starts on the type chosen before", () => {
  it("Business kept in this tab: step 2 opens on Business with the name; nothing kept: Individual as before", async () => {
    window.sessionStorage.setItem(prefillKey(), JSON.stringify({ accountType: "business", fullName: "Asha Rao" }));
    render(<PhoneBuy words={WORDS} actions={buyActions()} canEdit email="asha@shop.in" verifyHref="/v?verify=1" />);
    await screen.findByText("+91 94294 92465");
    fireEvent.click(screen.getAllByRole("radio")[1]);
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Business" })).toHaveAttribute("aria-pressed", "true"));
    expect(screen.getByLabelText("Full name")).toHaveValue("Asha Rao");
    cleanup();
    window.sessionStorage.clear();
    render(<PhoneBuy words={WORDS} actions={buyActions()} canEdit email="asha@shop.in" verifyHref="/v?verify=1" />);
    await screen.findByText("+91 94294 92465");
    fireEvent.click(screen.getAllByRole("radio")[1]);
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByRole("button", { name: "Individual" })).toHaveAttribute("aria-pressed", "true");
  });
});

describe("review: after Stop on a shop without a number, the page says at once what went back", () => {
  it("Get a phone number drawn with a refunded status: the refund line is above the steps", async () => {
    render(<PhoneBuy words={WORDS} actions={buyActions()} canEdit email="asha@shop.in" verifyHref="/v?verify=1" kyc={{ status: STATUS({ state: "not_started", accountType: null, reserve: { ...HELD, state: "refunded" } }), actions: actionsFor() }} />);
    await screen.findByText("+91 94294 92465");
    expect(document.querySelector('[data-part="reserve"]')).toHaveTextContent("₹499 was given back to your balance.");
  });
});

describe("review: the refund line above the steps follows the verification as it is now", () => {
  it("after a new Start (step 3) and Back, it no longer says the money was given back", async () => {
    const actions = actionsFor({ start: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "created", reserve: HELD }) })) });
    render(<PhoneBuy words={WORDS} actions={buyActions()} canEdit email="asha@shop.in" verifyHref="/v?verify=1" kyc={{ status: STATUS({ state: "not_started", accountType: null, reserve: { ...HELD, state: "refunded" } }), actions }} />);
    await screen.findByText("+91 94294 92465");
    expect(document.querySelector('[data-part="phone-buy"] > [data-part="reserve"]')).toHaveTextContent("given back");
    fireEvent.click(screen.getAllByRole("radio")[1]);
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Asha Rao" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    fireEvent.click(screen.getByRole("button", { name: "Start verification" }));
    await waitFor(() => expect(actions.start).toHaveBeenCalled());
    fireEvent.click(await screen.findByRole("button", { name: "Back" }));
    expect(document.querySelector('[data-part="phone-buy"] > [data-part="reserve"]')).toBeNull();
  });
});

describe("review of the batch: a lost connection never freezes the page", () => {
  it("2. Start and Stop that cannot reach the server: busy clears, the sentence says try again, the buttons work again", async () => {
    const a = actionsFor({ start: vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))) });
    draw(STATUS({ state: "not_started", accountType: null }), a);
    fireEvent.click(screen.getByRole("button", { name: "Start verification" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We could not reach the server just now. Check your connection and try again; what you typed is kept.");
    expect(screen.getByRole("button", { name: "Start verification" })).toBeEnabled();
    cleanup();
    const b = actionsFor({ cancel: vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))) });
    draw(STATUS({ state: "in_progress", step: "pan", reserve: HELD }), b);
    fireEvent.click(screen.getByRole("button", { name: "Stop and get my credits back" }));
    fireEvent.click(await screen.findByRole("button", { name: "Yes, stop and give it back" }));
    expect(await screen.findByText(/We could not reach the server just now/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stop and get my credits back" })).toBeEnabled();
  });
});

describe("review of a2846a45: the verification step inside Get a phone number reads the status while papers are filled in", () => {
  it("A2: in_progress is read again (every 30 s): a PAN that does not match shows without a reload", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const status = vi.fn(async () => STATUS({ state: "in_progress", step: "pan", steps: { pan: true, aadhaar: false }, panCheck: "name_mismatch" }));
    await toStep3({ kyc: { status: STATUS({ state: "in_progress", step: "aadhaar", steps: { pan: true, aadhaar: false } }), actions: actionsFor({ status }) } });
    await vi.advanceTimersByTimeAsync(31_000);
    expect(await screen.findByText("The name does not match the PAN card. Type it exactly as on the card.")).toBeInTheDocument();
    vi.useRealTimers();
  });
});

describe("review of ed28e7bd", () => {
  it("(1) a slow first status read inside Get a phone number never puts the page back to 'Start verification' after a Start", async () => {
    let answer: (s: KycStatus) => void = () => undefined;
    const status = vi.fn(() => new Promise<KycStatus>((r) => (answer = r)));
    const actions = actionsFor({ status, start: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "created" }) })) });
    await toStep3({ kyc: { status: STATUS({ state: "not_started", accountType: null }), actions } });
    await waitFor(() => expect(status).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Start verification" }));
    expect(await screen.findByLabelText("Phone number")).toBeInTheDocument();
    answer(STATUS({ state: "not_started", accountType: null }));
    await new Promise((r) => setTimeout(r, 0));
    expect(screen.queryByRole("button", { name: "Start verification" })).toBeNull();
  });
  it("(2) a step that throws at once (not even a promise) leaves no button blocked", async () => {
    const a = actionsFor({ start: vi.fn(() => { throw new Error("boom"); }) as unknown as VerifyActions["start"] });
    draw(STATUS({ state: "not_started", accountType: null }), a);
    fireEvent.click(screen.getByRole("button", { name: "Start verification" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We could not reach the server just now.");
    expect(screen.getByRole("button", { name: "Start verification" })).toBeEnabled();
  });
});
