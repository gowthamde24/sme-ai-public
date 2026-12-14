import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const jar = new Map<string, string>();
const deleted: string[] = [];
vi.mock("next/headers", () => ({ cookies: async () => ({ get: (k: string) => (jar.has(k) ? { value: jar.get(k)! } : undefined), delete: (k: string) => (deleted.push(k), jar.delete(k)) }) }));
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", () => ({ apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { SIGNUP_AD_COOKIE, metaCookie, readSignupAd, writeSignupAd } from "./signup-ad";
import { sendSignupAd } from "./signup-ad-send";

beforeEach(() => {
  jar.clear();
  deleted.length = 0;
  apiRequest.mockReset();
});
afterEach(() => vi.restoreAllMocks());

describe('"Tell Meta that I signed up" on the sign-up form (owner, 14 Dec 2026; C1: POST /v1/signup/ad-measurement)', () => {
  it("the cookie holds one event id and the page address, and reads back only well-formed values", () => {
    const v = writeSignupAd({ eventId: "7c0e2f6a-1111-2222-3333-444455556666", pageUrl: "https://stack19.com/signup?type=x" });
    expect(readSignupAd(v)).toEqual({ eventId: "7c0e2f6a-1111-2222-3333-444455556666", pageUrl: "https://stack19.com/signup?type=x" });
    expect(readSignupAd("bad")).toBeNull();
    expect(readSignupAd("short|https%3A%2F%2Fx")).toBeNull();
    expect(readSignupAd(`7c0e2f6a-1111-2222|${encodeURIComponent("javascript:alert(1)")}`)).toBeNull();
    expect(metaCookie("fb.1.1733900001234.AbC_1")).toBe("fb.1.1733900001234.AbC_1");
    expect(metaCookie("<script>")).toBeNull();
  });
  it("after the set-up: sends the same id once with Meta's cookies, forgets the cookie; nothing when there was no tick; a refusal never fails the set-up", async () => {
    expect(await sendSignupAd("tok")).toBe("none");
    expect(apiRequest).not.toHaveBeenCalled();
    jar.set(SIGNUP_AD_COOKIE, writeSignupAd({ eventId: "7c0e2f6a-1111-2222-3333-444455556666", pageUrl: "https://stack19.com/signup" }));
    jar.set("_fbc", "fb.1.1733900001234.AbC_1");
    apiRequest.mockResolvedValueOnce(null);
    expect(await sendSignupAd("tok")).toBe("sent");
    expect(apiRequest).toHaveBeenCalledWith("/v1/signup/ad-measurement", "tok", { method: "POST", body: JSON.stringify({ event_id: "7c0e2f6a-1111-2222-3333-444455556666", page_url: "https://stack19.com/signup", fbc: "fb.1.1733900001234.AbC_1", fbp: null }) });
    expect(deleted).toContain(SIGNUP_AD_COOKIE);
    jar.set(SIGNUP_AD_COOKIE, writeSignupAd({ eventId: "7c0e2f6a-1111-2222-3333-444455556667", pageUrl: "https://stack19.com/signup" }));
    apiRequest.mockRejectedValueOnce(new Error("404"));
    expect(await sendSignupAd("tok")).toBe("failed");
    expect(jar.has(SIGNUP_AD_COOKIE)).toBe(false);
  });
});
