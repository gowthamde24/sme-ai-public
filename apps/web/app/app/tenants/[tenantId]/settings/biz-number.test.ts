import { afterEach, describe, expect, it, vi } from "vitest";

const readNumber = vi.fn();
const readOwnAll = vi.fn();
vi.mock("@/lib/phone-picker/source", () => ({ readNumber: (...a: unknown[]) => readNumber(...a), readOwnAll: (...a: unknown[]) => readOwnAll(...a) }));

import { readBusinessNumber } from "./settings-v6-data";

const T = "22222222-2222-4222-8222-222222222222";
const own = (state: string) => ({ number: "+919429390517", display: "+91 94293 90517", type: "mobile", state, label: null });
afterEach(() => {
  vi.unstubAllEnvs();
  readNumber.mockReset();
  readOwnAll.mockReset();
});

describe("Settings' business number comes from the numbers list, like the Phone numbers page (19 Dec 2026)", () => {
  it("each state of the list, worded like the Phone numbers rows; the display digits", async () => {
    vi.stubEnv("PHONE_PICKER", "1");
    const cases: [string, string][] = [["calls_on", "on"], ["kyc_pending", "kyc_pending"], ["getting_ready", "getting_ready"], ["ready", "off"], ["calls_off", "off"]];
    for (const [api, ours] of cases) {
      readNumber.mockResolvedValueOnce({ mode: "ok", own: own(api) });
      expect(await readBusinessNumber("tok", T)).toEqual({ state: ours, number: "+91 94293 90517" });
    }
  });
  it("no number is 'none'; a list that could not be read is null (never 'no number')", async () => {
    vi.stubEnv("PHONE_PICKER", "1");
    readNumber.mockResolvedValueOnce({ mode: "ok", own: null });
    expect(await readBusinessNumber("tok", T)).toEqual({ state: "none", number: null });
    readNumber.mockResolvedValueOnce({ mode: "unread" });
    expect(await readBusinessNumber("tok", T)).toBeNull();
  });
  it("the picker's staging sample reads its own list", async () => {
    vi.stubEnv("PHONE_PICKER", "mock");
    readOwnAll.mockResolvedValueOnce([own("calls_on")]);
    expect(await readBusinessNumber("tok", T)).toEqual({ state: "on", number: "+91 94293 90517" });
    expect(readNumber).not.toHaveBeenCalled();
  });
  it("ONE phone rule: calls on without a proving call is 'checking'; proven (ready) or an older API (no state) is 'on'", async () => {
    vi.stubEnv("PHONE_PICKER", "1");
    readNumber.mockResolvedValue({ mode: "ok", own: own("calls_on") });
    expect((await readBusinessNumber("tok", T, "getting_ready"))?.state).toBe("checking");
    expect((await readBusinessNumber("tok", T, "ready"))?.state).toBe("on");
    expect((await readBusinessNumber("tok", T, undefined))?.state).toBe("on");
  });
});
