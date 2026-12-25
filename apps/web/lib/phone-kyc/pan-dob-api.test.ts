import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiRequestError } from "@/lib/api/client";
import { kycPan } from "@/lib/api/business-kyc";

const T = "55555555-5555-4555-8555-555555555555";
const OK = { state: "in_progress", account_type: "individual", step: "aadhaar", steps: { pan: false, aadhaar: false }, missing: [], reason: null };
const body = (call: unknown[]) => JSON.parse(String((call[2] as { body: string }).body));
beforeEach(() => request.mockReset());

describe("the PAN step sends pan_dob, and still works with an API from before it", () => {
  it("sends pan_dob as YYYY-MM-DD", async () => {
    request.mockResolvedValueOnce(OK);
    await kycPan("tok", T, "ABCDE1234F", "Asha Rao", "1975-08-15");
    expect(body(request.mock.calls[0])).toEqual({ pan_number: "ABCDE1234F", holder_name: "Asha Rao", pan_dob: "1975-08-15" });
  });
  it("today's API refuses the unknown field (422 validation_error naming pan_dob): sent once more without it", async () => {
    request.mockRejectedValueOnce(new ApiRequestError(422, "validation_error", "Invalid input: pan_dob", undefined, undefined, undefined, { fields: ["pan_dob"] }));
    request.mockResolvedValueOnce(OK);
    expect((await kycPan("tok", T, "ABCDE1234F", "Asha Rao", "1975-08-15")).state).toBe("in_progress");
    expect(request).toHaveBeenCalledTimes(2);
    expect(body(request.mock.calls[1])).toEqual({ pan_number: "ABCDE1234F", holder_name: "Asha Rao" });
  });
  it("any other refusal is not retried", async () => {
    request.mockRejectedValueOnce(new ApiRequestError(422, "kyc_refused", "No.", "pan_dob_mismatch"));
    await expect(kycPan("tok", T, "ABCDE1234F", "Asha Rao", "1975-08-15")).rejects.toBeInstanceOf(ApiRequestError);
    expect(request).toHaveBeenCalledTimes(1);
  });
});
