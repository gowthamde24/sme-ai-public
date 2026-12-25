import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }) }));

import { appDict } from "@/i18n/app";
import type { AccountType, KycStatus } from "@/lib/api/business-kyc";
import type { OwnNumber } from "@/lib/phone-picker/types";

import { prefillKey } from "./kyc-shared";
import { VerifyBusiness, type VerifyActions } from "./VerifyBusiness";

/**
 * The owner's real shop, 24 Dec 2026: on a number the shop already owned, "Business" was chosen in step 2, Start went through, and the details form had no "Business name" and saved "Individual"
 * (the API has no type until the details are saved, and nothing was kept in this tab). The real API is copied here: Start answers `account_type: null`.
 */
const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("pick.")));
const STATUS = (over: Partial<KycStatus> = {}): KycStatus => ({ state: "created", accountType: null, step: null, steps: {}, missing: [], reason: null, ...over });
const OWN: OwnNumber = { number: "+919429492465", display: "+91 94294 92465", type: "mobile", state: "calls_off", label: null };
const actionsFor = (over: Partial<VerifyActions> = {}): VerifyActions => ({
  status: vi.fn(async () => null),
  start: vi.fn(async () => ({ ok: true as const, data: STATUS() })),
  details: vi.fn(async (input: Record<string, unknown>) => ({ ok: true as const, data: STATUS({ state: "in_progress", accountType: input.accountType as AccountType, step: "pan", steps: {} }) })),
  pan: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "in_progress", step: "pan" }) })),
  gst: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "in_progress" }) })),
  aadhaar: vi.fn(async () => ({ ok: true as const, data: { url: "https://digilocker.example/x" } })),
  submit: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "submitted" }) })),
  cancel: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "not_started" }) })),
  uploadUrl: "/up",
  ...over,
});
const draw = (status: KycStatus, a = actionsFor()) => render(<VerifyBusiness words={WORDS} status={status} own={OWN} canEdit actions={a} buyHref="/b?buy=1" />);
const step2 = () => document.querySelector('[data-step="2"]') as HTMLElement;
const docs = () => [...document.querySelectorAll("[data-doc]")].map((e) => e.getAttribute("data-doc"));

function fillDetails(business: boolean) {
  if (business) fireEvent.change(screen.getByLabelText("Business name"), { target: { value: "Rao Textiles" } });
  fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Asha Rao" } });
  fireEvent.change(screen.getByLabelText("Phone number"), { target: { value: "+91 98765 43210" } });
  fireEvent.change(screen.getByLabelText("Billing address"), { target: { value: "12 Main Road, Anantapur" } });
  fireEvent.change(screen.getByLabelText("City"), { target: { value: "Anantapur" } });
  fireEvent.change(screen.getByLabelText("State"), { target: { value: "Andhra Pradesh" } });
  fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "515001" } });
  fireEvent.click(document.querySelector('input[type="checkbox"]') as HTMLElement);
  fireEvent.click(screen.getByText("Save and continue"));
}

afterEach(cleanup);
beforeEach(() => window.sessionStorage.clear());

describe("the account type chosen in step 2 is the one saved (owner's real shop, 24 Dec 2026)", () => {
  it("Business on a number already owned: Start, the Business name field, account_type business in the details, then PAN, Aadhaar and GST", async () => {
    const a = actionsFor();
    draw(STATUS({ state: "not_started" }), a);
    fireEvent.click(screen.getByRole("button", { name: "Business" }));
    fireEvent.click(screen.getByRole("button", { name: "Start verification" }));
    await waitFor(() => expect(a.start).toHaveBeenCalledWith("business"));
    expect(await screen.findByLabelText("Business name")).toBeInTheDocument();
    expect(step2()).toHaveTextContent("Business");
    expect(step2()).not.toHaveTextContent("Individual");
    fillDetails(true);
    await waitFor(() => expect(a.details).toHaveBeenCalledWith(expect.objectContaining({ accountType: "business", businessName: "Rao Textiles" })));
    await waitFor(() => expect(docs()).toEqual(["pan", "aadhaar", "gst"]));
  });

  it("Individual stays as it was: no Business name, account_type individual, then PAN and Aadhaar", async () => {
    const a = actionsFor();
    draw(STATUS({ state: "not_started" }), a);
    fireEvent.click(screen.getByRole("button", { name: "Start verification" }));
    await waitFor(() => expect(a.start).toHaveBeenCalledWith("individual"));
    expect(await screen.findByLabelText("Full name")).toBeInTheDocument();
    expect(screen.queryByLabelText("Business name")).toBeNull();
    fillDetails(false);
    await waitFor(() => expect(a.details).toHaveBeenCalledWith(expect.objectContaining({ accountType: "individual", businessName: "" })));
    await waitFor(() => expect(docs()).toEqual(["pan", "aadhaar"]));
  });

  it("a reload between Start and the details keeps the choice (this tab remembers it)", async () => {
    const a = actionsFor();
    draw(STATUS({ state: "not_started" }), a);
    fireEvent.click(screen.getByRole("button", { name: "Business" }));
    fireEvent.click(screen.getByRole("button", { name: "Start verification" }));
    await screen.findByLabelText("Business name");
    expect(JSON.parse(window.sessionStorage.getItem(prefillKey()) ?? "{}")).toMatchObject({ accountType: "business" });
    cleanup();
    draw(STATUS());
    expect(screen.getByLabelText("Business name")).toBeInTheDocument();
    expect(document.querySelector('[data-part="ask-type"]')).toBeNull();
  });

  it("with no type known (another tab, storage gone) the person is asked again, never 'Individual' by default", async () => {
    draw(STATUS());
    expect(document.querySelector('[data-part="ask-type"]')).not.toBeNull();
    expect(document.querySelector('[data-part="details"]')).toBeNull();
    expect(step2()).not.toHaveTextContent("Individual");
    fireEvent.click(screen.getAllByRole("button", { name: "Business" }).at(-1) as HTMLElement);
    expect(screen.getByLabelText("Business name")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Individual" }).at(-1) as HTMLElement);
    expect(screen.queryByLabelText("Business name")).toBeNull();
  });

  it("the server's type wins over an old choice in this tab", () => {
    window.sessionStorage.setItem(prefillKey(), JSON.stringify({ accountType: "individual" }));
    draw(STATUS({ accountType: "business" }));
    expect(screen.getByLabelText("Business name")).toBeInTheDocument();
  });

  it("Individual saved, nothing verified: Change to Business sends the details again for the same account, then PAN, Aadhaar and GST", async () => {
    const a = actionsFor();
    draw(STATUS({ state: "in_progress", accountType: "individual", step: "pan", steps: { pan: false, aadhaar: false } }), a);
    expect(document.querySelector('[data-part="type-saved"]')).toHaveTextContent("Account type: Individual");
    expect(docs()).toEqual(["pan", "aadhaar"]);
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Business" }).at(-1) as HTMLElement);
    fillDetails(true);
    await waitFor(() => expect(a.details).toHaveBeenCalledWith(expect.objectContaining({ accountType: "business", businessName: "Rao Textiles" })));
    await waitFor(() => expect(docs()).toEqual(["pan", "aadhaar", "gst"]));
    expect(document.querySelector('[data-part="type-saved"]')).toHaveTextContent("Account type: Business");
    expect(a.start).not.toHaveBeenCalled();
    expect(a.cancel).not.toHaveBeenCalled();
  });

  it("the phone service refuses the second details: the refusal is said, the form stays, and 'Keep it as it was' gives back the Individual steps", async () => {
    const a = actionsFor({ details: vi.fn(async () => ({ ok: false as const, error: "refused" as const, reason: "refused" as const })) });
    draw(STATUS({ state: "in_progress", accountType: "individual", step: "pan", steps: { pan: false, aadhaar: false } }), a);
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Business" }).at(-1) as HTMLElement);
    fillDetails(true);
    expect(await screen.findByRole("alert")).toHaveTextContent("The phone service did not accept the new details. Your account stays as it was");
    expect(screen.getByLabelText("Business name")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Keep it as it was" }));
    expect(docs()).toEqual(["pan", "aadhaar"]);
    expect(document.querySelector('[data-part="type-saved"]')).toHaveTextContent("Account type: Individual");
  });

  it("a 422 on the details sent again (step_order) says the details were not accepted, not 'finish the earlier step'", async () => {
    const a = actionsFor({ details: vi.fn(async () => ({ ok: false as const, error: "refused" as const, reason: "step_order" as const })) });
    draw(STATUS({ state: "in_progress", accountType: "individual", step: "pan", steps: { pan: false, aadhaar: false } }), a);
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Business" }).at(-1) as HTMLElement);
    fillDetails(true);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The phone service did not accept the new details.");
    expect(alert).not.toHaveTextContent("earlier step");
  });

  it("switching the type inside Change keeps what was typed", () => {
    draw(STATUS({ state: "in_progress", accountType: "individual", step: "pan", steps: { pan: false, aadhaar: false } }));
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Asha Rao" } });
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "Ananthapuramu" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Business" }).at(-1) as HTMLElement);
    expect(screen.getByLabelText("Business name")).toBeInTheDocument();
    expect(screen.getByLabelText("Full name")).toHaveValue("Asha Rao");
    expect(screen.getByLabelText("City")).toHaveValue("Ananthapuramu");
  });

  it("no Change while the phone service's status could not be read (no steps, no step)", () => {
    draw(STATUS({ state: "in_progress", accountType: "individual", step: null, steps: {} }));
    expect(screen.queryByRole("button", { name: "Change" })).toBeNull();
  });

  it("once a document is in (or Aadhaar is checked) the type can no longer be changed here", () => {
    draw(STATUS({ state: "in_progress", accountType: "individual", step: "aadhaar", steps: { pan: true, aadhaar: false } }));
    expect(screen.queryByRole("button", { name: "Change" })).toBeNull();
    cleanup();
    draw(STATUS({ state: "in_progress", accountType: "individual", step: "pan", steps: { pan: false, aadhaar: false }, aadhaarVerified: true }));
    expect(screen.queryByRole("button", { name: "Change" })).toBeNull();
  });
});

describe("a business PAN refused on a person's account says so", () => {
  const file = () => new File([new Uint8Array([1, 2, 3])], "pan.png", { type: "image/png" });
  const sendPan = (pan: string) => {
    fireEvent.change(screen.getByLabelText("PAN number"), { target: { value: pan } });
    fireEvent.change(screen.getByLabelText("Name on the PAN card"), { target: { value: "Asha Rao" } });
    fireEvent.change(screen.getByLabelText("Day"), { target: { value: "15" } });
    fireEvent.change(screen.getByLabelText("Month"), { target: { value: "08" } });
    fireEvent.change(screen.getByLabelText("Year"), { target: { value: "1975" } });
    fireEvent.change(screen.getByLabelText("PAN card photo or PDF"), { target: { files: [file()] } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
  };
  const refusing = () => actionsFor({ pan: vi.fn(async () => ({ ok: false as const, error: "refused" as const, reason: "refused" as const })) });

  it("4th letter not P on an Individual account: the hint names Business and the way to it", async () => {
    vi.stubGlobal("fetch", vi.fn());
    draw(STATUS({ state: "in_progress", accountType: "individual", step: "pan" }), refusing());
    sendPan("AAFCR1234K");
    await waitFor(() => expect(document.querySelector('[data-part="pan-business"]')).not.toBeNull());
    const hint = document.querySelector('[data-part="pan-business"]') as HTMLElement;
    expect(hint).toHaveTextContent("This PAN belongs to a business, not a person");
    expect(hint).toHaveTextContent("Tap “Change” beside the account type above, choose Business");
    expect(hint).not.toHaveTextContent("Stop");
    vi.unstubAllGlobals();
  });

  it("a person's PAN (4th letter P), a business account, a name that does not match, or a network failure: no hint", async () => {
    vi.stubGlobal("fetch", vi.fn());
    const a = refusing();
    draw(STATUS({ state: "in_progress", accountType: "individual", step: "pan" }), a);
    sendPan("ABCPR1234K");
    await waitFor(() => expect(a.pan).toHaveBeenCalled());
    expect(document.querySelector('[data-part="pan-business"]')).toBeNull();
    cleanup();
    const b = refusing();
    draw(STATUS({ state: "in_progress", accountType: "business", step: "pan" }), b);
    sendPan("AAFCR1234K");
    await waitFor(() => expect(b.pan).toHaveBeenCalled());
    expect(document.querySelector('[data-part="pan-business"]')).toBeNull();
    cleanup();
    const m = actionsFor({ pan: vi.fn(async () => ({ ok: false as const, error: "refused" as const, reason: "pan_mismatch" as const })) });
    draw(STATUS({ state: "in_progress", accountType: "individual", step: "pan" }), m);
    sendPan("AAFCR1234K");
    await waitFor(() => expect(m.pan).toHaveBeenCalled());
    expect(document.querySelector('[data-part="pan-business"]')).toBeNull();
    cleanup();
    const c = actionsFor({ pan: vi.fn(async () => ({ ok: false as const, error: "down" as const })) });
    draw(STATUS({ state: "in_progress", accountType: "individual", step: "pan" }), c);
    sendPan("AAFCR1234K");
    await waitFor(() => expect(c.pan).toHaveBeenCalled());
    expect(document.querySelector('[data-part="pan-business"]')).toBeNull();
    vi.unstubAllGlobals();
  });
});

describe("the kept choice is drawn only in the browser (the server and the browser draw the same first page)", () => {
  it("a server render ignores the tab's storage; the browser then uses it", async () => {
    const { renderToString } = await import("react-dom/server");
    window.sessionStorage.setItem(prefillKey(), JSON.stringify({ accountType: "business" }));
    const html = renderToString(<VerifyBusiness words={WORDS} status={STATUS()} own={OWN} canEdit actions={actionsFor()} buyHref="/b?buy=1" />);
    expect(html).toContain('data-part="ask-type"');
    expect(html).not.toContain("Business name");
    draw(STATUS());
    expect(screen.getByLabelText("Business name")).toBeInTheDocument();
  });
});

describe("the API's new refusals (#1780) have their own sentences", () => {
  it("pan_is_business points to Change; account_type_fixed asks to contact us", async () => {
    vi.stubGlobal("fetch", vi.fn());
    const file = () => new File([new Uint8Array([1, 2, 3])], "pan.png", { type: "image/png" });
    for (const [reason, words] of [
      ["pan_is_business", "This PAN belongs to a business, not a person. Tap “Change”"],
      ["account_type_fixed", "The PAN is already verified for the account type you chose first."],
    ] as const) {
      const a = actionsFor({ pan: vi.fn(async () => ({ ok: false as const, error: "refused" as const, reason })) });
      draw(STATUS({ state: "in_progress", accountType: "individual", step: "pan", steps: { pan: false, aadhaar: false } }), a);
      fireEvent.change(screen.getByLabelText("PAN number"), { target: { value: "AAFCR1234K" } });
      fireEvent.change(screen.getByLabelText("Name on the PAN card"), { target: { value: "Asha Rao" } });
      fireEvent.change(screen.getByLabelText("Day"), { target: { value: "15" } });
      fireEvent.change(screen.getByLabelText("Month"), { target: { value: "08" } });
      fireEvent.change(screen.getByLabelText("Year"), { target: { value: "1975" } });
      fireEvent.change(screen.getByLabelText("PAN card photo or PDF"), { target: { files: [file()] } });
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
      expect(await screen.findByRole("alert")).toHaveTextContent(words);
      cleanup();
    }
    vi.unstubAllGlobals();
  });
});

describe("English letters in the details and the PAN name (owner, 25 Dec 2026)", () => {
  it("the hints say it; Telugu in a field is said at once, before anything is sent", () => {
    window.sessionStorage.setItem(prefillKey(), JSON.stringify({ accountType: "business" }));
    draw(STATUS());
    expect(document.querySelector('[data-field="kyc-biz"]')).toHaveTextContent("Type in English letters, as on the card.");
    expect(document.querySelector('[data-field="kyc-addr"]')).toHaveTextContent("Type in English letters, as on the certificate.");
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "ధర్మవరం" } });
    expect(document.querySelector('[data-field="kyc-city"]') ?? document.body).toHaveTextContent("Please use English letters here.");
  });
});
