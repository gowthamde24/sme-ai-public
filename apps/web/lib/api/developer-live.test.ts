import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.hoisted(() => vi.fn());
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiAuthError, ApiRequestError } from "./client";
import { disableLive, enableLive, formReady, getLive, liveFailOf, parseLive, PROMISES } from "./developer-live";

const T = "99999999-9999-4999-8999-999999999999";
beforeEach(() => request.mockReset());
describe("live access: C1's answers, checked", () => {
  it("reads the object strictly: a closed status, a date, a closed hour; nothing else passes", () => {
    expect(parseLive({ status: "enabled", kyc_verified: true, contract_version: "v1", a2p_declared_on: "2026-12-04T00:00:00Z", a2p_operator: "Airtel", hours_end: "21:00", has_own_number: true, available: true })).toMatchObject({ status: "enabled", a2pDeclaredOn: "2026-12-04", hoursEnd: "21:00", hasOwnNumber: true });
    expect(parseLive({ status: "off", available: false }).available).toBe(false);
    expect(() => parseLive({ status: "weird", available: true })).toThrow();
    expect(parseLive({ status: "off", available: true, hours_end: "23:30", a2p_declared_on: "not a date" })).toMatchObject({ hoursEnd: null, a2pDeclaredOn: null });
  });
  it("the card is drawn only when the API says available (off or 404 = no card); any other failure is thrown, never hidden", async () => {
    request.mockResolvedValueOnce({ status: "off", available: false });
    expect(await getLive("tok", T)).toBeNull();
    request.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await getLive("tok", T)).toBeNull();
    request.mockResolvedValueOnce({ status: "off", available: true, kyc_verified: false });
    expect((await getLive("tok", T))?.available).toBe(true);
    request.mockRejectedValueOnce(new ApiRequestError(500, "boom", "x"));
    await expect(getLive("tok", T)).rejects.toThrow();
  });
  it("enable sends the seven promises as true and the four values; disable is a plain POST", async () => {
    request.mockResolvedValueOnce({ status: "enabled", available: true });
    await enableLive("tok", T, { contractVersion: "v1", declaredOn: "2026-12-04", operator: "Airtel", hoursEnd: "21:00" });
    const [path, , init] = request.mock.calls[0];
    expect(path).toBe(`/v1/tenants/${T}/developer/live/enable`);
    const body = JSON.parse(init.body);
    expect(body).toMatchObject({ contract_version: "v1", a2p_declared_on: "2026-12-04", a2p_operator: "Airtel", hours_end: "21:00" });
    expect(Object.keys(body.promises).sort()).toEqual(["authorised", "contract_read", "hours_and_stop", "keys_secret", "leads_asked", "no_bad_data", "operator_told"]);
    expect(Object.values(body.promises).every((v) => v === true)).toBe(true);
    request.mockResolvedValueOnce({ status: "off", available: true });
    await disableLive("tok", T);
    expect(request.mock.calls[1][0]).toBe(`/v1/tenants/${T}/developer/live/disable`);
  });
  it("the current contract version and the promise ids come with the answer even when it is off (the version ACCEPTED stays separate); a bad version is dropped; the form needs the version and every id this screen knows", () => {
    const off = parseLive({ status: "off", available: false, current_contract_version: "2026-12-05", promise_ids: [...PROMISES] });
    expect(off).toMatchObject({ contractVersion: null, currentContractVersion: "2026-12-05" });
    expect(formReady(off)).toBe(true);
    expect(parseLive({ status: "off", available: true, current_contract_version: "<b>x</b>", promise_ids: [...PROMISES] }).currentContractVersion).toBeNull();
    expect(formReady(parseLive({ status: "off", available: true, current_contract_version: "v1", promise_ids: ["authorised"] }))).toBe(false);
    expect(formReady(parseLive({ status: "off", available: true, current_contract_version: "v1", promise_ids: [...PROMISES, "new_one"] }))).toBe(false);
    expect(formReady(parseLive({ status: "off", available: true, promise_ids: [...PROMISES] }))).toBe(false);
  });
  it("refusals are closed words; a sign-out is passed on", () => {
    const by = (code: string, status = 409) => liveFailOf(new ApiRequestError(status, code, "x"));
    expect(by("live_promise_missing", 422)).toEqual({ ok: false, error: "promise" });
    expect(by("live_not_verified")).toEqual({ ok: false, error: "verify" });
    expect(by("no_own_number")).toEqual({ ok: false, error: "number" });
    expect(by("live_suspended")).toEqual({ ok: false, error: "suspended" });
    expect(by("live_not_available", 422)).toEqual({ ok: false, error: "na" });
    expect(by("invalid_live_access", 422)).toEqual({ ok: false, error: "invalid" });
    expect(by("mfa_required", 403)).toEqual({ ok: false, error: "mfa" });
    expect(by("something", 403)).toEqual({ ok: false, error: "forbidden" });
    expect(by("something", 500)).toEqual({ ok: false, error: "other" });
    expect(() => liveFailOf(new ApiAuthError())).toThrow();
  });
});
