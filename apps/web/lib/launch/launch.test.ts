import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const apiPublicRequest = vi.fn();
vi.mock("@/lib/api/client", () => ({ apiPublicRequest: (...a: unknown[]) => apiPublicRequest(...a) }));

import { CLOSED, forgetLaunch, parseLaunch, readLaunch, signupMode, signupOpen, siteLaunched } from "./launch";

beforeEach(() => {
  forgetLaunch();
  apiPublicRequest.mockReset();
});
afterEach(() => vi.unstubAllEnvs());

describe("the LAUNCH switch, read at request time (C1's docs/contracts/launch.md)", () => {
  it("reads only {open:false} or {open:true, since}; anything else is closed", () => {
    expect(parseLaunch({ open: true, since: "2026-12-20T04:30:00Z" })).toEqual({ open: true, since: "2026-12-20T04:30:00Z" });
    expect(parseLaunch({ open: true, since: "soon" })).toEqual({ open: true, since: null });
    expect(parseLaunch({ open: "yes" })).toEqual(CLOSED);
    expect(parseLaunch(null)).toEqual(CLOSED);
  });
  it("the build setting decides who asks: 0 never, auto the switch, anything else open (local stacks, tests)", async () => {
    expect(signupMode("0")).toBe("never");
    expect(signupMode("auto")).toBe("switch");
    expect(signupMode(undefined)).toBe("open");
    expect(signupMode("1")).toBe("open");
    vi.stubEnv("NEXT_PUBLIC_SIGNUP_OPEN", "0");
    expect(await signupOpen()).toBe(false);
    vi.stubEnv("NEXT_PUBLIC_SIGNUP_OPEN", "");
    expect(await signupOpen()).toBe(true);
    expect(await siteLaunched()).toBe(false); // an open local build keeps the site's words as they are
    expect(apiPublicRequest).not.toHaveBeenCalled();
  });
  it("auto: asks the API, keeps the answer 20 seconds, and opens the site's after-launch words only when it says open", async () => {
    vi.stubEnv("NEXT_PUBLIC_SIGNUP_OPEN", "auto");
    apiPublicRequest.mockResolvedValue({ open: true, since: "2026-12-20T04:30:00Z" });
    expect(await readLaunch(1_000)).toEqual({ open: true, since: "2026-12-20T04:30:00Z" });
    expect(await readLaunch(15_000)).toEqual({ open: true, since: "2026-12-20T04:30:00Z" });
    expect(apiPublicRequest).toHaveBeenCalledTimes(1);
    expect(apiPublicRequest).toHaveBeenCalledWith("/v1/public/launch");
    apiPublicRequest.mockResolvedValue({ open: false });
    expect(await readLaunch(22_000)).toEqual(CLOSED);
    expect(apiPublicRequest).toHaveBeenCalledTimes(2);
  });
  it("auto: the API cannot be asked: the last answer stands; with none it is closed (never open by guess)", async () => {
    vi.stubEnv("NEXT_PUBLIC_SIGNUP_OPEN", "auto");
    apiPublicRequest.mockRejectedValue(new Error("down"));
    expect(await signupOpen()).toBe(false);
    apiPublicRequest.mockResolvedValueOnce({ open: true });
    expect(await readLaunch(100_000)).toEqual({ open: true, since: null });
    expect(await readLaunch(200_000)).toEqual({ open: true, since: null });
    expect(await siteLaunched()).toBe(true);
  });
});
