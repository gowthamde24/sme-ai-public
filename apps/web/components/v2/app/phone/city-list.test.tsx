import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }) }));

import { appDict } from "@/i18n/app";
import type { KycStatus } from "@/lib/api/business-kyc";
import type { OwnNumber } from "@/lib/phone-picker/types";

import { VerifyBusiness, type VerifyActions } from "./VerifyBusiness";

const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("pick.")));
const OWN: OwnNumber = { number: "+919429492465", display: "+91 94294 92465", type: "mobile", state: "calls_off", label: null };
const CREATED: KycStatus = { state: "created", accountType: "individual", step: null, steps: {}, missing: [], reason: null };
const actionsFor = (over: Partial<VerifyActions> = {}): VerifyActions => ({
  status: vi.fn(async () => null),
  start: vi.fn(),
  details: vi.fn(async () => ({ ok: true as const, data: { ...CREATED, state: "in_progress" as const, step: "pan" } })),
  pan: vi.fn(),
  gst: vi.fn(),
  aadhaar: vi.fn(),
  submit: vi.fn(),
  pin: vi.fn(async () => ({ state: "Andhra Pradesh", city: "Ananthapuramu", names: ["Dharmavaram", "Dharmavaram Bazar"] })),
  uploadUrl: "/up",
  ...over,
}) as unknown as VerifyActions;
afterEach(cleanup);

const fillRest = () => {
  fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Asha Rao" } });
  fireEvent.change(screen.getByLabelText("Phone number"), { target: { value: "+91 98765 43210" } });
  fireEvent.change(screen.getByLabelText("Billing address"), { target: { value: "12 Main Road, Dharmavaram" } });
  fireEvent.click(document.querySelector('input[type="checkbox"]') as HTMLElement);
};

describe("the city is a pick list after the PIN (owner, 25 Dec 2026)", () => {
  it("PIN 515671: the district Ananthapuramu is chosen, Dharmavaram and Sri Sathya Sai are on the list; the hint says district or nearest big city", async () => {
    render(<VerifyBusiness words={WORDS} status={CREATED} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    expect(document.querySelector('[data-field="kyc-city"]')).toHaveTextContent("Your district or the nearest big city, not the village or small town.");
    fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "515671" } });
    await waitFor(() => expect(screen.getByLabelText("City")).toHaveValue("Ananthapuramu"));
    const list = screen.getByLabelText("City") as HTMLSelectElement;
    const names = [...list.options].map((o) => o.textContent);
    expect(names.slice(1, 4)).toEqual(["Ananthapuramu", "Dharmavaram", "Dharmavaram Bazar"]);
    expect(names).toContain("Sri Sathya Sai");
    expect(names.at(-1)).toBe("My city is not here");
  });
  it("'My city is not here' opens the free field", async () => {
    render(<VerifyBusiness words={WORDS} status={CREATED} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "515671" } });
    await waitFor(() => expect(screen.getByLabelText("City")).toHaveValue("Ananthapuramu"));
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "__other" } });
    expect((screen.getByLabelText("City") as HTMLElement).tagName).toBe("INPUT");
  });
  it("the phone service refuses the city: what was typed stays, the list opens, and the sentence says what to choose", async () => {
    const a = actionsFor({ details: vi.fn(async () => ({ ok: false as const, error: "invalid" as const, fieldReasons: { city: "city_not_found" } })) });
    render(<VerifyBusiness words={WORDS} status={CREATED} own={OWN} canEdit actions={a} buyHref="/b" />);
    fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "515671" } });
    await waitFor(() => expect(screen.getByLabelText("City")).toHaveValue("Ananthapuramu"));
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "__other" } });
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "Dharmavaram Town" } });
    fillRest();
    fireEvent.click(screen.getByText("Save and continue"));
    await waitFor(() => expect(a.details).toHaveBeenCalled());
    await waitFor(() => expect((screen.getByLabelText("City") as HTMLElement).tagName).toBe("SELECT"));
    expect(document.querySelector('[data-field="kyc-city"]')).toHaveTextContent("Choose the nearest big city or your district. Your full address stays as you wrote it.");
    expect(screen.getByLabelText("Full name")).toHaveValue("Asha Rao");
    expect(screen.getByLabelText("Billing address")).toHaveValue("12 Main Road, Dharmavaram");
  });
});

describe("review of the batch: after a refused city", () => {
  it("3. 'My city is not here' opens the free field again", async () => {
    const a = actionsFor({ details: vi.fn(async () => ({ ok: false as const, error: "invalid" as const, fieldReasons: { city: "city_not_found" } })) });
    render(<VerifyBusiness words={WORDS} status={CREATED} own={OWN} canEdit actions={a} buyHref="/b" />);
    fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "515671" } });
    await waitFor(() => expect(screen.getByLabelText("City")).toHaveValue("Ananthapuramu"));
    fillRest();
    fireEvent.click(screen.getByText("Save and continue"));
    await waitFor(() => expect(a.details).toHaveBeenCalled());
    expect((screen.getByLabelText("City") as HTMLElement).tagName).toBe("SELECT");
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "__other" } });
    expect((screen.getByLabelText("City") as HTMLElement).tagName).toBe("INPUT");
  });
  it("10. a PIN the directory does not know: one sentence", async () => {
    render(<VerifyBusiness words={WORDS} status={CREATED} own={OWN} canEdit actions={actionsFor({ pin: vi.fn(async () => null) })} buyHref="/b" />);
    fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "999999" } });
    expect(await screen.findByText("We could not find this PIN code. Choose the state and type the city yourself.")).toBeInTheDocument();
  });
});
