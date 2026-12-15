import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

const apiMe = vi.fn();
vi.mock("./api", () => ({ apiMe: (...a: unknown[]) => apiMe(...a) }));

import { isStaffAccount, staffConsoleHref } from "./is-staff";

describe("is this person staff? (the Workspaces page, owner 15 Dec 2026)", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    apiMe.mockReset();
  });
  it("asks nothing unless the console is on with the real API", async () => {
    for (const v of ["", "mock", "0"]) {
      vi.stubEnv("STAFF_CONSOLE", v);
      expect(await isStaffAccount("tok")).toBe(false);
    }
    expect(apiMe).not.toHaveBeenCalled();
  });
  it("an answer, or a missing second factor, is staff; not_staff and any failure are not", async () => {
    vi.stubEnv("STAFF_CONSOLE", "1");
    apiMe.mockResolvedValueOnce({});
    expect(await isStaffAccount("tok")).toBe(true);
    expect(apiMe).toHaveBeenCalledWith("tok");
    apiMe.mockRejectedValueOnce(new ApiRequestError(403, "second_factor_required", "x"));
    expect(await isStaffAccount("tok")).toBe(true);
    apiMe.mockRejectedValueOnce(new ApiRequestError(403, "forbidden", "x"));
    expect(await isStaffAccount("tok")).toBe(true);
    for (const e of [new ApiRequestError(403, "not_staff", "x"), new ApiRequestError(503, "api_unreachable", "x"), new ApiRequestError(404, "not_found", "x"), new ApiAuthError("401"), new Error("contract")]) {
      apiMe.mockRejectedValueOnce(e);
      expect(await isStaffAccount("tok")).toBe(false);
    }
  });
  it("links to the console's own host when there is one, else /staff here", () => {
    expect(staffConsoleHref("https://ops.stack19.com")).toBe("https://ops.stack19.com/staff");
    expect(staffConsoleHref(null)).toBe("/staff");
  });
});
