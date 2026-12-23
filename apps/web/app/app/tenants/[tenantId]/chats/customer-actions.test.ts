import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";

const h = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`NEXT_REDIRECT:${to}`); } }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", email: "e@example.test", accessToken: "tok" }) }));
vi.mock("@/lib/api/whatsapp", async (orig) => {
  const real = await orig<typeof import("@/lib/api/whatsapp")>();
  const wrap = (n: string) => (...a: unknown[]) => h.api(n, ...a);
  return { ...real, markNotCustomer: wrap("mark"), checkNotCustomer: wrap("check"), confirmCustomer: wrap("yes"), setNumberUse: wrap("use"), unignoreNumber: wrap("undo") };
});

import { markNotCustomerAction, setNumberUseAction, unignoreNumberAction } from "./customer-actions";

const T = "11111111-1111-4111-8111-111111111111";
const L = "22222222-2222-4222-8222-222222222222";
const R = "33333333-3333-4333-8333-333333333333";
beforeEach(() => h.api.mockReset());

describe("Not a customer: closed outcomes (review of #1733)", () => {
  it("passes the same request id through, and answers what the API says", async () => {
    h.api.mockResolvedValueOnce({ ignored: true, removed: true, contactsRemoved: 1, visitsCancelled: [], canSendAfterUndo: true });
    expect(await markNotCustomerAction(T, L, R)).toMatchObject({ ok: true, data: { removed: true } });
    expect(h.api).toHaveBeenCalledWith("mark", "tok", T, L, R);
  });
  it.each([
    [new ApiRequestError(403, "mfa_required", "x"), "mfa"],
    [new ApiRequestError(409, "erasure_key_missing", "x"), "erasure_key_missing"],
    [new ApiRequestError(409, "has_business_records", "x"), "has_business_records"],
    [new ApiRequestError(409, "no_number_to_ignore", "x"), "no_number"],
    [new ApiRequestError(403, "forbidden", "x"), "forbidden"],
    [new ApiRequestError(404, "not_found", "x"), "gone"],
    [new ApiRequestError(422, "invalid", "x"), "refused"],
    [new ApiRequestError(502, "bad_gateway", "x"), "unknown"],
    [new ApiRequestError(503, "api_unreachable", "x"), "unknown"],
    [new Error("lost"), "unknown"],
  ])("%s -> %s", async (error, word) => {
    h.api.mockRejectedValueOnce(error);
    expect(await markNotCustomerAction(T, L, R)).toEqual({ ok: false, error: word });
  });
  it("bad ids and words never reach the API", async () => {
    expect(await markNotCustomerAction(T, L, "x")).toMatchObject({ ok: false });
    expect(await setNumberUseAction(T, "both")).toMatchObject({ ok: false });
    expect(await unignoreNumberAction(T, "x")).toMatchObject({ ok: false });
    expect(h.api).not.toHaveBeenCalled();
  });
});
