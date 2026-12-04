import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => h.request(...a) }));

import { ApiContractError } from "./client";
import { postCallComplaint } from "./call-complaints";

const T = "66666666-6666-4666-8666-666666666666";
const C = "33333333-3333-4333-8333-333333333333";
beforeEach(() => h.request.mockReset());

describe("POST /call-complaints", () => {
  it("sends the kind and the call, and reads the count", async () => {
    h.request.mockResolvedValue({ id: "c1", complaints_10d: 2, warn: false, paused: false });
    expect(await postCallComplaint("tok", T, "regulator", C)).toEqual({ id: "c1", complaints10d: 2, warn: false, paused: false });
    const [path, token, init] = h.request.mock.calls[0];
    expect(path).toBe(`/v1/tenants/${T}/call-complaints`);
    expect(token).toBe("tok");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ kind: "regulator", call_id: C });
  });
  it("without a call the body has the kind only", async () => {
    h.request.mockResolvedValue({ id: "c1", complaints_10d: 1, warn: false, paused: false });
    await postCallComplaint("tok", T, "to_business", null);
    expect(JSON.parse(h.request.mock.calls[0][2].body)).toEqual({ kind: "to_business" });
  });
  it("a bad id or kind is refused before any request; an answer that is not the shape is an error", async () => {
    await expect(postCallComplaint("tok", "nope", "regulator", C)).rejects.toBeInstanceOf(ApiContractError);
    await expect(postCallComplaint("tok", T, "regulator", "../x")).rejects.toBeInstanceOf(ApiContractError);
    await expect(postCallComplaint("tok", T, "angry" as never, C)).rejects.toBeInstanceOf(ApiContractError);
    expect(h.request).not.toHaveBeenCalled();
    h.request.mockResolvedValue({ nonsense: true });
    await expect(postCallComplaint("tok", T, "regulator", C)).rejects.toBeInstanceOf(ApiContractError);
  });
});
