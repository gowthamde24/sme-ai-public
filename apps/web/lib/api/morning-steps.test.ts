import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { parseMorningSteps, readMorningSteps } from "./morning-steps";

const T = "66666666-6666-4666-8666-666666666666";
beforeEach(() => request.mockReset());

describe("the two extra Get-started steps of the morning page", () => {
  it("reads only the two it knows, as yes or no; the four first steps and anything odd are ignored", () => {
    expect(parseMorningSteps({ get_started: { steps: [{ key: "connect_tools", done: true }, { key: "opening_hours", done: false }, { key: "handover_rules", done: true }, { key: "opening_hours", done: "yes" }, 5] } })).toEqual({ opening_hours: false, handover_rules: true });
  });
  it("a step the API left out stays absent (never guessed); get_started null or missing is null", () => {
    expect(parseMorningSteps({ get_started: { steps: [{ key: "handover_rules", done: false }] } })).toEqual({ handover_rules: false });
    expect(parseMorningSteps({ get_started: null })).toBeNull();
    expect(parseMorningSteps({})).toBeNull();
    expect(parseMorningSteps(null)).toBeNull();
  });
  it("is optional: a system without the morning page (404), a bad id or any failure gives null; an expired sign-in is passed on", async () => {
    request.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await readMorningSteps("tok", T)).toBeNull();
    expect(await readMorningSteps("tok", "nope")).toBeNull();
    expect(request).toHaveBeenCalledTimes(1);
    request.mockRejectedValueOnce(new Error("boom"));
    expect(await readMorningSteps("tok", T)).toBeNull();
    request.mockRejectedValueOnce(new ApiAuthError());
    await expect(readMorningSteps("tok", T)).rejects.toBeInstanceOf(ApiAuthError);
  });
  it("reads the workspace's own morning page", async () => {
    request.mockResolvedValueOnce({ get_started: { steps: [{ key: "opening_hours", done: true }] } });
    expect(await readMorningSteps("tok", T)).toEqual({ opening_hours: true });
    expect(request.mock.calls[0][0]).toBe(`/v1/tenants/${T}/today/morning`);
  });
});
