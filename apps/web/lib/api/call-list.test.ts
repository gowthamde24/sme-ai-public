import { beforeEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.fn();
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { releaseCallPerson } from "./call-list";

const T = "00000000-0000-4000-8000-00000000000a";
const E = "00000000-0000-4000-8000-00000000000e";
const P = "00000000-0000-4000-8000-000000000001";

describe("the call list of an employee", () => {
  beforeEach(() => apiRequest.mockReset().mockResolvedValue({ ok: true }));
  it("takes a person off the list the way the API offers it: DELETE of that person", async () => {
    await releaseCallPerson("tok", T, E, P);
    expect(apiRequest).toHaveBeenCalledExactlyOnceWith(`/v1/tenants/${T}/employees/${E}/call-list/people/${P}`, "tok", { method: "DELETE" });
  });
  it("sends nothing for an id that is not one", async () => {
    await expect(releaseCallPerson("tok", T, E, "nope")).rejects.toThrow();
    expect(apiRequest).not.toHaveBeenCalled();
  });
});
