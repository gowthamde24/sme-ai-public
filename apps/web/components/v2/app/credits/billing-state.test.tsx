// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));
vi.mock("@/app/app/tenants/[tenantId]/billing/billing-address-actions", () => ({}));

import { appDict } from "@/i18n/app";
import { ApiRequestError } from "@/lib/api/client";
import { failOf } from "@/lib/api/credits";
import { parseBusinessProfile } from "@/lib/api/gstin";
import { readBillingAddress } from "@/lib/billing-address";
import { GST_STATES, isGstStateCode } from "@/lib/gst-states";

import { BillingAddressForm } from "./BillingAddressForm";

afterEach(cleanup);
const words = appDict("en") as Record<string, string>;

describe("the state before a payment (C1's invoice-and-receipt contract)", () => {
  it("409 billing_state_required is its own word, not 'something went wrong'", () => {
    expect(failOf(new ApiRequestError(409, "billing_state_required", "Before you pay, choose your state"))).toEqual({ ok: false, error: "billing_state" });
    expect(failOf(new ApiRequestError(409, "seller_details_missing", "Payments are not open yet. Nothing was charged."))).toEqual({ ok: false, error: "not_open" });
  });
  it("reads the billing details, and an API without them yet answers nulls", () => {
    expect(parseBusinessProfile({ gstin: null, state: null })).toMatchObject({ stateCode: null, legalName: null, pin: null });
    expect(parseBusinessProfile({ gstin: null, state: null, legal_name: "Sample Silks", address: "1 Sample Road", city: "Sampleton", state_code: "37", billing_state: "Andhra Pradesh", pin: "515001" })).toMatchObject({ legalName: "Sample Silks", stateCode: "37", billingState: "Andhra Pradesh", pin: "515001" });
  });
  it("offers today's state codes by name, with Other Territory last and no code of a state that no longer exists", () => {
    const codes = GST_STATES.map((s) => s.code);
    expect(codes).toContain("36");
    expect(codes).toContain("37");
    expect(codes.at(-1)).toBe("97");
    for (const old of ["25", "28", "99"]) {
      expect(codes).not.toContain(old);
      expect(isGstStateCode(old)).toBe(true); // a saved one is still understood
    }
  });
  it("checks the fields as the API does; empty clears, and every key is always sent", () => {
    expect(readBillingAddress({ stateCode: "37" })).toEqual({ ok: true, value: { legalName: null, address: null, city: null, stateCode: "37", pin: null } });
    for (const [bad, field] of [[{ pin: "012345" }, "pin"], [{ stateCode: "40" }, "stateCode"], [{ address: "abc" }, "address"], [{ city: "a" }, "city"]] as const) expect(readBillingAddress(bad)).toEqual({ ok: false, field });
  });
});

describe("Business billing details", () => {
  const business = { gstin: null, state: null, legalName: "Sample Silks", address: null, city: null, stateCode: null, billingState: null, pin: null };
  it("is plain labelled fields, keeps what is saved when only the state is chosen, and says when it is saved", async () => {
    const save = vi.fn(async () => ({ ok: true as const }));
    render(<BillingAddressForm business={business} words={words} save={save} securityHref="/s" />);
    fireEvent.change(screen.getByLabelText("State"), { target: { value: "37" } });
    fireEvent.click(screen.getByRole("button", { name: "Save billing details" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Saved."));
    expect(save).toHaveBeenCalledWith({ legalName: "Sample Silks", address: "", city: "", stateCode: "37", pin: "" });
  });
  it("points at a wrong field without calling the server, and offers Security when the two-step code is needed", async () => {
    const save = vi.fn(async () => ({ ok: false as const, error: "mfa" as const }));
    render(<BillingAddressForm business={business} words={words} save={save} securityHref="/s" />);
    fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "12" } });
    fireEvent.click(screen.getByRole("button", { name: "Save billing details" }));
    expect(screen.getByRole("alert")).toHaveTextContent("six digits");
    expect(save).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "515001" } });
    fireEvent.click(screen.getByRole("button", { name: "Save billing details" }));
    await waitFor(() => expect(screen.getByRole("link", { name: "Open Security" })).toHaveAttribute("href", "/s"));
  });
});
