import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ role: "owner", search: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: h.role }) }));
vi.mock("@/lib/api/call-search", async (orig) => ({ ...(await orig<typeof import("@/lib/api/call-search")>()), searchCalls: (...a: unknown[]) => h.search(...a) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { searchCallsAction } from "./actions";

const T = "22222222-2222-4222-8222-222222222222";
const PAGE = { items: [], hasMore: false, limited: false, nextOffset: null };
const input = (over: Record<string, unknown> = {}) => ({ q: "silk saree", who: "any", direction: "any", offset: 0, ...over });
beforeEach(() => {
  vi.stubEnv("CALL_SEARCH_SCREENS", "1");
  h.role = "owner";
  h.search.mockReset().mockResolvedValue(PAGE);
});

describe("Search inside calls (the action)", () => {
  it("the Owner and an Admin search with the clean words; the page comes back", async () => {
    expect(await searchCallsAction(T, input({ q: "  silk   saree " }))).toEqual({ ok: true, page: PAGE });
    expect(h.search).toHaveBeenCalledWith("tok", T, { q: "silk saree", who: "any", direction: "any", offset: 0 });
    h.role = "admin";
    expect((await searchCallsAction(T, input())).ok).toBe(true);
  });
  it("Sales and Viewers are refused before the API is asked", async () => {
    for (const role of ["sales", "viewer"]) {
      h.role = role;
      expect(await searchCallsAction(T, input())).toEqual({ ok: false, error: "forbidden" });
    }
    expect(h.search).not.toHaveBeenCalled();
  });
  it("words that are too short or too many are not sent; odd choices fall back to 'any' and an odd offset to 0", async () => {
    expect(await searchCallsAction(T, input({ q: "a" }))).toEqual({ ok: false, error: "short" });
    expect(await searchCallsAction(T, input({ q: "a b c d e f g" }))).toEqual({ ok: false, error: "long" });
    expect(h.search).not.toHaveBeenCalled();
    await searchCallsAction(T, input({ who: "robot", direction: 5, offset: -3 }));
    expect(h.search).toHaveBeenCalledWith("tok", T, { q: "silk saree", who: "any", direction: "any", offset: 0 });
    await searchCallsAction(T, input({ who: "caller", direction: "outbound", offset: 20 }));
    expect(h.search).toHaveBeenLastCalledWith("tok", T, { q: "silk saree", who: "caller", direction: "outbound", offset: 20 });
  });
  it("the flag off or a bad workspace id: not there, nothing asked", async () => {
    vi.stubEnv("CALL_SEARCH_SCREENS", "");
    expect(await searchCallsAction(T, input())).toEqual({ ok: false, error: "down" });
    vi.stubEnv("CALL_SEARCH_SCREENS", "1");
    expect(await searchCallsAction("nope", input())).toEqual({ ok: false, error: "down" });
    expect(h.search).not.toHaveBeenCalled();
  });
  it("each failure is a closed word: 403, a missing route (404) or a busy one (503), a server error, a lost line; a lost session goes to sign-in", async () => {
    h.search.mockRejectedValueOnce(new ApiRequestError(403, "forbidden", "x"));
    expect(await searchCallsAction(T, input())).toEqual({ ok: false, error: "forbidden" });
    h.search.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await searchCallsAction(T, input())).toEqual({ ok: false, error: "down" });
    h.search.mockRejectedValueOnce(new ApiRequestError(503, "calls_unavailable", "x"));
    expect(await searchCallsAction(T, input())).toEqual({ ok: false, error: "down" });
    h.search.mockRejectedValueOnce(new ApiRequestError(500, "boom", "x"));
    expect(await searchCallsAction(T, input())).toEqual({ ok: false, error: "net" });
    h.search.mockRejectedValueOnce(new Error("network"));
    expect(await searchCallsAction(T, input())).toEqual({ ok: false, error: "net" });
    h.search.mockRejectedValueOnce(new ApiAuthError());
    await expect(searchCallsAction(T, input())).rejects.toThrow("redirect:/login");
  });
});
