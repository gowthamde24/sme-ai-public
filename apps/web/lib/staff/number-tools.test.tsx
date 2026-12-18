import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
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
import { kycMoves, parseNumberTools, sampleNumberToolsJson, setupMove } from "./number-tools";
import { failureOf } from "./source";

const T = "00000000-0000-4000-8000-000000000001";
const N = "7a7a7a7a-0000-4000-8000-000000000002";
const reason = (confirm?: string) => ({ code: "support_ticket", text: "The shop called about its number", ...(confirm !== undefined ? { confirm } : {}) });
const errOf = (run: () => unknown) => {
  try {
    run();
    return null;
  } catch (e) {
    return (e as { code?: string }).code ?? "thrown";
  }
};
const none = () => null;
afterEach(() => {
  cleanup();
  controlAction.mockReset();
  apiRequest.mockReset();
});

describe("the number tools (C1's #1574 + PR-5: by row id)", () => {
  it("reads the numbers, the set-ups and the verification with their ids; a row without an id keeps its place but gets no id", () => {
    const t = parseNumberTools(sampleNumberToolsJson());
    expect(t.numbers.map((n) => [n.last4, n.state, n.id])).toEqual([["2464", "calls_on", "7a7a7a7a-0000-4000-8000-000000000001"], ["0517", "getting_ready", N]]);
    expect(t.settingUp[0]).toMatchObject({ last4: "7781", state: "mapped", attempts: 2 });
    expect(t.verification).toEqual({ state: "stuck", reason: "pan_mismatch" });
    expect(parseNumberTools({ numbers: { items: [{ last4: "1234", state: "calls_on" }] } }).numbers[0]!.id).toBeNull();
    expect(parseNumberTools({}).verification).toBeNull();
  });

  it("each state offers only its moves", () => {
    expect(["started", "bought", "mapped", "routed", "needs_team", "attached"].map((state) => setupMove({ id: null, last4: "1", state, reason: null, attempts: null }))).toEqual(["needs_team", "needs_team", "needs_team", "needs_team", "retry", null]);
    expect(kycMoves({ state: "stuck", reason: null })).toEqual(["in_progress", "created"]);
    expect(kycMoves({ state: "submitted", reason: null })).toEqual(["in_progress"]);
    expect(kycMoves({ state: "verified", reason: null })).toEqual([]);
  });

  it("sends the API's own bodies, by id", async () => {
    apiRequest.mockResolvedValue({});
    await apiControl("tok", { kind: "number_state", tenantId: T, id: N, state: "ready" }, reason("READY"));
    expect(apiRequest).toHaveBeenLastCalledWith(`/v1/admin/businesses/${T}/numbers/state`, "tok", { method: "POST", body: JSON.stringify({ reason_code: "support_ticket", reason_text: "The shop called about its number", confirm: "READY", id: N, state: "ready" }) });
    await apiControl("tok", { kind: "number_renewal", tenantId: T, id: N, renew: false }, reason("STOP"));
    expect(apiRequest).toHaveBeenLastCalledWith(`/v1/admin/businesses/${T}/numbers/renewal`, "tok", { method: "POST", body: JSON.stringify({ reason_code: "support_ticket", reason_text: "The shop called about its number", confirm: "STOP", id: N, renew: false }) });
    await apiControl("tok", { kind: "kyc_reset", tenantId: T, to: "in_progress" }, reason());
    expect(apiRequest).toHaveBeenLastCalledWith(`/v1/admin/businesses/${T}/verification/reset`, "tok", { method: "POST", body: JSON.stringify({ reason_code: "support_ticket", reason_text: "The shop called about its number", to: "in_progress" }) });
  });

  it("the sample refuses what the database refuses: ready = the Owner and READY; set-up moves and reset = owner and support; renewal = owner and finance with STOP / RENEW", () => {
    const ready = { kind: "number_state" as const, tenantId: T, id: N, state: "ready" as const };
    expect(errOf(() => sampleControl(ready, reason("READY"), "owner", none))).toBeNull();
    expect(errOf(() => sampleControl(ready, reason("READY"), "support", none))).toBe("forbidden");
    expect(errOf(() => sampleControl(ready, reason("ready"), "owner", none))).toBe("confirm_mismatch");
    expect(errOf(() => sampleControl({ ...ready, state: "needs_team" }, reason(), "support", none))).toBeNull();
    expect(errOf(() => sampleControl({ kind: "kyc_reset", tenantId: T, to: "created" }, reason(), "support", none))).toBeNull();
    expect(errOf(() => sampleControl({ kind: "kyc_reset", tenantId: T, to: "created" }, reason(), "finance", none))).toBe("forbidden");
    const stop = { kind: "number_renewal" as const, tenantId: T, id: N, renew: false };
    expect(errOf(() => sampleControl(stop, reason("STOP"), "finance", none))).toBeNull();
    expect(errOf(() => sampleControl(stop, reason("STOP"), "support", none))).toBe("forbidden");
    expect(errOf(() => sampleControl(stop, reason("RENEW"), "owner", none))).toBe("confirm_mismatch");
  });

  it("the server action passes only what the card could have made; the refusals have their own words", async () => {
    vi.resetModules();
    vi.doUnmock("@/app/staff/control-actions");
    const { checkRequest } = await import("@/app/staff/control-actions");
    expect(await checkRequest({ kind: "number_state", tenantId: T, id: N, state: "ready" })).not.toBeNull();
    expect(await checkRequest({ kind: "number_state", tenantId: T, id: "+919429492464", state: "ready" })).toBeNull(); // the id, never a number
    expect(await checkRequest({ kind: "number_state", tenantId: T, id: N, state: "released" })).toBeNull();
    expect(await checkRequest({ kind: "kyc_reset", tenantId: T, to: "verified" })).toBeNull();
    expect(failureOf(new ApiRequestError(409, "no_call_evidence", "x"))).toBe("no_call_evidence");
    expect(failureOf(new ApiRequestError(404, "number_not_found", "x"))).toBe("number_not_found");
  });

  it("the card: the Owner gets Mark working (only while getting ready) and the renewal; support gets the set-up moves and the reset; a row without an id has no button", () => {
    const t = parseNumberTools(sampleNumberToolsJson());
    const owner = renderToStaticMarkup(<NumberToolsCard tools={t} tenantId={T} role="owner" />);
    expect(owner.match(/data-part="num-ready"/g)).toHaveLength(1);
    expect(owner.match(/data-part="num-stop"/g)).toHaveLength(1); // only the number with a rent row
    expect(owner).not.toContain("num-renew"); // it renews (PR-5's renews: true): only Stop
    expect(owner).toContain('data-part="num-team"');
    expect(owner).toContain('data-part="kyc-in_progress"');
    expect(owner).toContain('data-part="kyc-created"');
    const support = renderToStaticMarkup(<NumberToolsCard tools={t} tenantId={T} role="support" />);
    expect(support).not.toContain("num-ready");
    expect(support).not.toContain("num-stop");
    expect(support).toContain('data-part="num-team"');
    expect(support).toContain('data-part="kyc-in_progress"');
    const noIds = renderToStaticMarkup(<NumberToolsCard tools={parseNumberTools({ numbers: { items: [{ last4: "1111", state: "getting_ready", rent_status: "active" }], setting_up: [{ last4: "2222", state: "mapped" }] } })} tenantId={T} role="owner" />);
    expect(noIds).not.toContain("<button");
    expect(noIds.match(/does not give the row&#x27;s id yet|does not give the row's id yet/g)).toHaveLength(2);
  });

  it("renews (PR-5): true = only Stop, false = only Renew again (and 'renewal stopped'), absent (older API) = both", () => {
    const one = (renews?: boolean) => parseNumberTools({ numbers: { items: [{ id: N, last4: "0517", state: "calls_on", rent_status: "active", ...(renews === undefined ? {} : { renews }) }] } });
    const html = (renews?: boolean) => renderToStaticMarkup(<NumberToolsCard tools={one(renews)} tenantId={T} role="owner" />);
    expect([html(true).includes("num-stop"), html(true).includes("num-renew")]).toEqual([true, false]);
    expect([html(false).includes("num-stop"), html(false).includes("num-renew"), html(false).includes("renewal stopped")]).toEqual([false, true, true]);
    expect([html().includes("num-stop"), html().includes("num-renew")]).toEqual([true, true]);
  });

  it("Mark working: READY typed, a reason, then the request by id; no_call_evidence is said in words", async () => {
    controlAction.mockResolvedValue({ ok: false, failure: "no_call_evidence" });
    render(<NumberToolsCard tools={parseNumberTools(sampleNumberToolsJson())} tenantId={T} role="owner" />);
    fireEvent.click(screen.getByRole("button", { name: "Mark working" }));
    fireEvent.click(screen.getByLabelText("A support ticket"));
    fireEvent.change(screen.getByLabelText(/Say what happened/), { target: { value: "The shop called about its number" } });
    fireEvent.change(screen.getByLabelText("Type READY to confirm"), { target: { value: "READY" } });
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    await waitFor(() => expect(controlAction).toHaveBeenCalledWith({ kind: "number_state", tenantId: T, id: N, state: "ready" }, "support_ticket", "The shop called about its number", "READY"));
    expect(await screen.findByRole("alert")).toHaveTextContent("No answered call of at least 10 seconds");
  });
});
