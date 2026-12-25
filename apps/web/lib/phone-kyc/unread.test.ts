import { beforeEach, describe, expect, it, vi } from "vitest";

/** A read that failed is not "nothing there" (review, 25 Dec 2026): a failed status fell to the old picker, a failed number list offered buying a second number. */
const flags = vi.hoisted(() => ({ kyc: "1" as "1" | "off" | "mock", picker: "1" as "1" | "off" | "mock" }));
vi.mock("@/lib/screens/flag", async (orig) => ({ ...(await orig<typeof import("@/lib/screens/flag")>()), kycPerClient: () => flags.kyc, phonePicker: () => flags.picker }));
const request = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { readOwnAllAndRent } from "@/lib/phone-picker/source";
import { readStatus, readStatusOrUnread } from "./source";

const T = "55555555-5555-4555-8555-555555555555";
beforeEach(() => {
  request.mockReset();
  flags.kyc = "1";
  flags.picker = "1";
});

describe("the verification status: unread is not 'not there'", () => {
  it("a 404 (the part is not on the API) is null; a 5xx or a refused connection is unread", async () => {
    request.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "Not found."));
    expect(await readStatusOrUnread("tok", T)).toBeNull();
    request.mockRejectedValueOnce(new ApiRequestError(503, "api_unreachable", "Down."));
    expect(await readStatusOrUnread("tok", T)).toBe("unread");
    request.mockRejectedValueOnce(new TypeError("fetch failed"));
    expect(await readStatusOrUnread("tok", T)).toBe("unread");
  });
  it("readStatus (the polls) keeps its old answer: null on any failure; a lost session still throws", async () => {
    request.mockRejectedValueOnce(new ApiRequestError(503, "api_unreachable", "Down."));
    expect(await readStatus("tok", T)).toBeNull();
    request.mockRejectedValueOnce(new ApiAuthError());
    await expect(readStatusOrUnread("tok", T)).rejects.toBeInstanceOf(ApiAuthError);
  });
  it("the flag off is null, as before", async () => {
    flags.kyc = "off";
    expect(await readStatusOrUnread("tok", T)).toBeNull();
    expect(request).not.toHaveBeenCalled();
  });
});

describe("the business's numbers: a failed list is unread, never 'no number'", () => {
  it("an answer is the numbers; a failure is an empty list marked unread", async () => {
    request.mockResolvedValueOnce({ numbers: [] });
    expect(await readOwnAllAndRent("tok", T)).not.toHaveProperty("unread");
    request.mockRejectedValueOnce(new ApiRequestError(500, "internal", "Oops."));
    expect(await readOwnAllAndRent("tok", T)).toEqual({ numbers: [], rent: null, unread: true });
  });
});
