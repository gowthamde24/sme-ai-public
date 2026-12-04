import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";
import { signinOf } from "@/lib/lead-desk/meta-signin";

import { GET } from "./route";

const api = vi.hoisted(() => ({ finish: vi.fn(), token: vi.fn() }));
vi.mock("@/lib/api/meta-finish", async (original) => ({ ...(await original<typeof import("@/lib/api/meta-finish")>()), finishMetaSignin: api.finish }));
vi.mock("@/lib/auth/session", () => ({ tokenIfSignedIn: api.token }));

const T = "11111111-1111-4111-8111-111111111111";
const call = (query: string) => GET(new NextRequest(`https://web.example/integrations/meta-leads/return${query}`));
const signedIn = () => api.token.mockResolvedValue("tok");
const signedOut = () => api.token.mockResolvedValue(null);

beforeEach(() => {
  vi.stubEnv("META_CONNECT_SCREENS", "1");
  signedIn();
});
afterEach(() => {
  vi.unstubAllEnvs();
  vi.clearAllMocks();
});

describe("Facebook's way back (the web finishes it with the person's own session)", () => {
  it("is not there while the screens are off", async () => {
    for (const v of ["", "mock"]) {
      vi.stubEnv("META_CONNECT_SCREENS", v);
      expect((await call("?state=s&code=c")).status).toBe(404);
    }
    expect(api.finish).not.toHaveBeenCalled();
  });
  it("sends state, code and error exactly as received, then opens the business's Lead sources with the result; nothing of them stays in the address, and no cookie is written", async () => {
    api.finish.mockResolvedValue({ tenantId: T, result: "connected" });
    const r = await call("?state=st%2Bate&code=AQ_secret");
    expect(api.finish).toHaveBeenCalledWith("tok", { state: "st+ate", code: "AQ_secret", error: null });
    expect(r.status).toBe(303);
    expect(r.headers.get("location")).toBe(`/app/tenants/${T}/lead-sources?meta=connected`);
    expect(r.headers.get("cache-control")).toBe("no-store");
    expect(r.headers.get("referrer-policy")).toBe("no-referrer");
    expect(r.headers.get("set-cookie")).toBeNull();
  });
  it("no business named (somebody else's sign-in) goes to /app with the result; a refusal on Facebook is passed on", async () => {
    api.finish.mockResolvedValue({ tenantId: null, result: "error" });
    expect((await call("?state=s&error=access_denied")).headers.get("location")).toBe("/app?meta=error");
    expect(api.finish).toHaveBeenCalledWith("tok", { state: "s", code: null, error: "access_denied" });
  });
  it("signed out: nothing is kept (no cookie, nothing in the sign-in address); the person signs in and is told to press Connect again", async () => {
    signedOut();
    const r = await call("?state=s1&code=c1");
    expect(r.headers.get("location")).toBe("/login?next=%2Fapp%3Fmeta%3Dexpired");
    expect(r.headers.get("set-cookie")).toBeNull();
    expect(api.finish).not.toHaveBeenCalled();
  });
  it("the second step due: the same, through the authenticator page; any other failure ends at /app?meta=error without logging the values", async () => {
    api.finish.mockRejectedValue(new ApiRequestError(403, "mfa_required", "x"));
    const r = await call("?state=s2&code=c2");
    expect(r.headers.get("location")).toBe("/auth/mfa?next=%2Fapp%3Fmeta%3Dexpired");
    expect(r.headers.get("set-cookie")).toBeNull();
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    api.finish.mockRejectedValue(new ApiRequestError(502, "meta_unavailable", "x"));
    expect((await call("?state=s3&code=c3")).headers.get("location")).toBe("/app?meta=error");
    expect(JSON.stringify(log.mock.calls)).not.toMatch(/s3|c3/);
  });
  it("nothing to finish (no state, an oversized one, control characters) is 'expired' and calls nothing", async () => {
    for (const q of ["", "?code=only", `?state=${"a".repeat(2001)}`, "?state=a%0Ab"]) expect((await call(q)).headers.get("location")).toBe("/app?meta=expired");
    expect(api.finish).not.toHaveBeenCalled();
    expect(signinOf(() => "a\nb")).toBeNull();
  });
});
