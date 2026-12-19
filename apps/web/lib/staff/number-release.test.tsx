import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const controlAction = vi.fn();
vi.mock("@/app/staff/control-actions", () => ({ controlAction: (...a: unknown[]) => controlAction(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/businesses/x" }));
vi.mock("next/dynamic", async () => { const m = await import("@/components/v2/app/staff/control-dialog"); return { default: () => m.ControlDialog }; });
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { NumberToolsCard } from "@/components/v2/app/staff/NumberToolsCard";
import { ApiRequestError } from "@/lib/api/client";

import { apiControl, sampleControl } from "./controls";
import type { NumberTools } from "./number-tools";
import { failureOf } from "./source";

const T = "00000000-0000-4000-8000-000000000001";
const N = "7a7a7a7a-0000-4000-8000-000000000001";
const TOOLS: NumberTools = { numbers: [{ id: N, last4: "2464", state: "calls_on", boughtAt: null, paidUntil: null, rentStatus: null }], settingUp: [], verification: null };
const reason = (confirm: string) => ({ code: "customer_asked", text: "The owner asked on the phone on 19 Dec", confirm });
afterEach(() => {
  cleanup();
  apiRequest.mockReset();
  controlAction.mockReset();
});

describe("give one number back (C1's PR-12)", () => {
  it("sends the row id, and RELEASE-ACTIVE only when typed", async () => {
    apiRequest.mockResolvedValue({});
    await apiControl("tok", { kind: "number_release", tenantId: T, id: N, forceWord: null }, reason("2464"));
    await apiControl("tok", { kind: "number_release", tenantId: T, id: N, forceWord: "RELEASE-ACTIVE" }, reason("2464"));
    expect(apiRequest.mock.calls[0]![0]).toBe(`/v1/admin/businesses/${T}/numbers/release`);
    expect(JSON.parse(apiRequest.mock.calls[0]![2].body)).toEqual({ reason_code: "customer_asked", reason_text: "The owner asked on the phone on 19 Dec", confirm: "2464", id: N });
    expect(JSON.parse(apiRequest.mock.calls[1]![2].body)).toMatchObject({ force_word: "RELEASE-ACTIVE" });
  });

  it("the sample: the staff Owner only, 20 characters of reason; the refusal has its own sentence", () => {
    const r = { kind: "number_release", tenantId: T, id: N, forceWord: null } as const;
    expect(() => sampleControl(r, reason("2464"), "support", () => null)).toThrow();
    expect(() => sampleControl(r, { ...reason("2464"), text: "asked" }, "owner", () => null)).toThrow();
    expect(() => sampleControl(r, reason("2464"), "owner", () => null)).not.toThrow();
    expect(failureOf(new ApiRequestError(422, "number_release_refused", "x"))).toBe("number_release_refused");
    expect(failureOf(new ApiRequestError(502, "number_provider_unavailable", "x"))).toBe("number_provider_unavailable");
    expect(failureOf(new ApiRequestError(503, "number_provider_unavailable", "x"))).toBe("number_provider_unavailable");
  });

  it("the button on each number for the staff Owner only; the dialog sends the force word as typed", async () => {
    controlAction.mockResolvedValue({ ok: true, data: { controls: null } });
    const sup = render(<NumberToolsCard tools={TOOLS} tenantId={T} role="support" />);
    expect(sup.container.querySelector('[data-part="num-release"]')).toBeNull();
    cleanup();
    render(<NumberToolsCard tools={TOOLS} tenantId={T} role="owner" />);
    fireEvent.click(document.querySelector('[data-part="num-release"]') as HTMLElement);
    await screen.findByRole("dialog");
    fireEvent.click(document.querySelector('input[type="radio"][value="customer_asked"]') as HTMLElement);
    fireEvent.change(document.querySelector("textarea") as HTMLElement, { target: { value: "The owner asked on the phone on 19 Dec" } });
    fireEvent.change(document.querySelector('[data-part="confirm"]') as HTMLElement, { target: { value: "2464" } });
    fireEvent.change(document.querySelector('[data-part="release-force"]') as HTMLElement, { target: { value: "RELEASE-ACTIVE" } });
    fireEvent.submit(document.querySelector('[data-part="control-form"]') as HTMLElement);
    await waitFor(() => expect(controlAction).toHaveBeenCalled());
    expect(controlAction.mock.calls[0]![0]).toEqual({ kind: "number_release", tenantId: T, id: N, forceWord: "RELEASE-ACTIVE" });
  });
});
