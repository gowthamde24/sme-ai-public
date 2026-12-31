import { afterEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => request(...a) }));
vi.mock("@/lib/mock/jar", () => ({ clearJar: vi.fn(async () => undefined), readJar: vi.fn(async () => null), writeJar: vi.fn(async () => undefined) }));

import { ApiRequestError } from "@/lib/api/client";
import { parseOwn } from "@/lib/api/numbers";

import { releaseNumber } from "./source";

const T = "22222222-2222-4222-8222-222222222222";
const ID = "33333333-3333-4333-8333-333333333333";
const OWN = { number: "+917000000001", display: "+91 70000 00001", type: "landline" as const, state: "calls_on" as const, label: null, id: ID };

describe("Release this number (C1's Release D)", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    request.mockReset();
  });
  it("reads the line's id from the API (none while it is getting ready)", () => {
    expect(parseOwn({ id: ID, number: "+917000000001", display: "x", type: "landline", state: "calls_on" }).id).toBe(ID);
    expect(parseOwn({ number: "+917000000001", display: "x", type: "landline", state: "calls_on" }).id).toBeUndefined();
  });
  it("off: refused; the typed number must be this one; 1: POST .../numbers/{id}/release {confirm:true}; released or release_pending; the second factor is said", async () => {
    expect(await releaseNumber("tok", T, OWN, "7000000001")).toMatchObject({ ok: false });
    expect(request).not.toHaveBeenCalled();
    vi.stubEnv("NUMBER_RELEASE", "1");
    vi.stubEnv("PHONE_PICKER", "1");
    expect(await releaseNumber("tok", T, OWN, "7000000058")).toEqual({ ok: false, error: "invalid" });
    expect(request).not.toHaveBeenCalled();
    request.mockResolvedValueOnce({ state: "released" });
    expect(await releaseNumber("tok", T, OWN, "+91 70000 00001")).toEqual({ ok: true, state: "released" });
    expect(request).toHaveBeenCalledWith(`/v1/tenants/${T}/numbers/${ID}/release`, "tok", { method: "POST", body: JSON.stringify({ confirm: true }) });
    request.mockResolvedValueOnce({ state: "release_pending" });
    expect(await releaseNumber("tok", T, OWN, "7000000001")).toEqual({ ok: true, state: "release_pending" });
    request.mockRejectedValueOnce(new ApiRequestError(403, "step_up_required", "x"));
    expect(await releaseNumber("tok", T, OWN, "7000000001")).toEqual({ ok: false, error: "step_up" });
    request.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x")); // (the code the API really sends)
    expect(await releaseNumber("tok", T, OWN, "7000000001")).toEqual({ ok: false, error: "step_up" });
    expect(await releaseNumber("tok", T, { ...OWN, id: null }, "7000000001")).toEqual({ ok: false, error: "unavailable" });
  });
});
