import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.hoisted(() => vi.fn());
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiContractError } from "./client";
import { getShareAddress, parseShareAddress } from "./sheet-share";

const T = "11111111-1111-4111-8111-111111111111";
beforeEach(() => request.mockReset());

describe("the address to share a Google Sheet with", () => {
  it("is the service account's address when it exists, and nothing when our key does not (the page then draws nothing)", async () => {
    request.mockResolvedValueOnce({ available: true, address: "stack19-sheets@proj.iam.gserviceaccount.com" });
    expect(await getShareAddress("tok", T)).toEqual({ available: true, address: "stack19-sheets@proj.iam.gserviceaccount.com" });
    expect(request).toHaveBeenCalledWith(`/v1/tenants/${T}/lead-sources/sheets/share-address`, "tok");
    request.mockResolvedValueOnce({ available: false });
    expect(await getShareAddress("tok", T)).toEqual({ available: false, address: null });
  });
  it("never an address that is not one; a workspace id that is not one is a contract error", async () => {
    for (const bad of ["<script>", "a b@c.com", "a@b", 7, null]) expect(parseShareAddress({ available: true, address: bad }), String(bad)).toEqual({ available: false, address: null });
    await expect(getShareAddress("tok", "nope")).rejects.toThrow(ApiContractError);
  });
});
