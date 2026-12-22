import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiContractError, ApiRequestError } from "@/lib/api/client";

const requireUser = vi.fn();
const apiRequest = vi.fn();
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { canSeeOutbound, capFrom, parseOutbound, pressPause, readOutbound, realOutboundOn, refusalRows, sampleOutboundJson, setDailyCap, whyOff } from "./outbound";
import { REFUSAL_WORDS, refusalText } from "./outbound-words";

const LIVE = { ...sampleOutboundJson(), mode: "live", live_confirmed: true, outbound_real: true, paused: false };
const keep = { ...process.env };

beforeEach(() => {
  vi.clearAllMocks();
  requireUser.mockResolvedValue({ id: "u1", email: "o@example.test", accessToken: "tok" });
  process.env.STAFF_CONSOLE = "1";
});
afterEach(() => {
  process.env = { ...keep };
});

describe("reading GET /v1/admin/telephony/outbound", () => {
  it("parses the contract's shape", () => {
    const s = parseOutbound(sampleOutboundJson());
    expect(s).toMatchObject({ mode: "sandbox", liveConfirmed: false, outboundReal: false, outboundEnabled: true, paused: false, dailyCapDefault: 20, callsToday: { placed: 12, refused: 5, answered: 9 }, abandonedRate24h: 1.5, workspacesWithOutboundOn: 3 });
    expect(s.refusalsByReason).toEqual({ no_proof_of_request: 2, outside_hours: 2, daily_cap: 1 });
  });
  it("the switches may be null (the API could not say); no cap and too few answered calls are null", () => {
    const s = parseOutbound({ ...sampleOutboundJson(), mode: null, live_confirmed: null, outbound_real: null, outbound_enabled: null, daily_cap_default: null, abandoned_rate_24h: null });
    expect(s).toMatchObject({ mode: null, liveConfirmed: null, outboundReal: null, outboundEnabled: null, dailyCapDefault: null, abandonedRate24h: null });
  });
  it("the pause is fail-closed: anything but an explicit false reads as paused", () => {
    expect(parseOutbound({ ...sampleOutboundJson(), paused: true, paused_reason: "Complaint check", paused_at: "2026-12-16T10:00:00Z" })).toMatchObject({ paused: true, pausedReason: "Complaint check" });
    expect(parseOutbound({ ...sampleOutboundJson(), paused: null }).paused).toBe(true);
    expect(parseOutbound({ ...sampleOutboundJson(), paused: undefined }).paused).toBe(true);
  });
  it("a wrong shape is an ApiContractError", () => {
    for (const bad of [{ mode: "loud" }, { calls_today: null }, { calls_today: { placed: -1, refused: 0, answered: 0 } }, { daily_cap_default: 0 }, { abandoned_rate_24h: "1.5" }, { abandoned_rate_24h: 101 }, { workspaces_with_outbound_on: 1.5 }, { refusals_by_reason: ["x"] }, { live_confirmed: "yes" }]) {
      expect(() => parseOutbound({ ...sampleOutboundJson(), ...bad }), JSON.stringify(bad)).toThrow(ApiContractError);
    }
  });
  it("owner, support and finance read it; a viewer does not", async () => {
    expect(["owner", "support", "finance"].every((r) => canSeeOutbound(r as never))).toBe(true);
    expect(canSeeOutbound("viewer" as never)).toBe(false);
    apiRequest.mockResolvedValueOnce(sampleOutboundJson());
    expect((await readOutbound("finance")).ok).toBe(true);
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/telephony/outbound", "tok");
    apiRequest.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await readOutbound("owner")).toEqual({ ok: false, failure: "not_found" });
  });
});

describe("the switches in plain words", () => {
  it("ON only when live, confirmed, the real switch on and not paused", () => {
    expect(realOutboundOn(parseOutbound(LIVE))).toBe(true);
    expect(whyOff(parseOutbound(LIVE))).toEqual([]);
    expect(realOutboundOn(parseOutbound({ ...LIVE, paused: true }))).toBe(false);
    expect(realOutboundOn(parseOutbound({ ...LIVE, outbound_real: null }))).toBe(false);
  });
  it("says one sentence per switch that keeps it off", () => {
    const lines = whyOff(parseOutbound({ ...sampleOutboundJson(), paused: true }));
    expect(lines).toHaveLength(4);
    expect(lines.join(" ")).toMatch(/sandbox mode/);
    expect(lines.join(" ")).toMatch(/Live mode is not confirmed/);
    expect(lines.join(" ")).toMatch(/OUTBOUND_REAL/);
    expect(lines.join(" ")).toMatch(/Staff have paused/);
    expect(whyOff(parseOutbound({ ...LIVE, mode: null }))[0]).toMatch(/could not say its telephony mode/);
  });
  it("refusals are words, not codes, most first; an unknown word is written from itself", () => {
    expect(refusalRows(parseOutbound({ ...sampleOutboundJson(), refusals_by_reason: { daily_cap: 1, no_proof_of_request: 4, holiday: 0 } }))).toEqual([["no_proof_of_request", 4], ["daily_cap", 1]]);
    expect(refusalText("outbound_paused_by_staff")).toBe(REFUSAL_WORDS.outbound_paused_by_staff);
    expect(refusalText("a_brand_new_rule")).toBe("A brand new rule");
    expect(Object.values(REFUSAL_WORDS).some((w) => /[a-z]_[a-z]/.test(w))).toBe(false); // no raw closed word in the words (the API switch names are capitals)
  });
});

describe("Pause / Resume (POST .../pause, owner only)", () => {
  it("only the owner; the typed word and the reason are checked before the API", async () => {
    expect(await pressPause("support", "pause", "PAUSE", "Complaint check")).toBe("not_owner");
    expect(await pressPause("owner", "pause", "pause", "Complaint check")).toBe("confirm_mismatch");
    expect(await pressPause("owner", "resume", "PAUSE", "Complaint check")).toBe("confirm_mismatch");
    expect(await pressPause("owner", "pause", "PAUSE", "x")).toBe("reason");
    expect(apiRequest).not.toHaveBeenCalled();
  });
  it("sends {paused, reason} only (the API has no typed word) and reads {paused}", async () => {
    apiRequest.mockResolvedValueOnce({ paused: true });
    expect(await pressPause("owner", "pause", "PAUSE", " Complaint check ")).toBe("paused");
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/telephony/outbound/pause", "tok", { method: "POST", body: JSON.stringify({ paused: true, reason: "Complaint check", confirm: "PAUSE" }) });
    apiRequest.mockResolvedValueOnce({ paused: false });
    expect(await pressPause("owner", "resume", "RESUME", "Check done")).toBe("resumed");
    expect(apiRequest).toHaveBeenLastCalledWith("/v1/admin/telephony/outbound/pause", "tok", { method: "POST", body: JSON.stringify({ paused: false, reason: "Check done", confirm: "RESUME" }) }); // C1's PR-2: the typed word goes to the API too
    apiRequest.mockResolvedValueOnce({ paused: true });
    expect(await pressPause("owner", "resume", "RESUME", "Check done")).toBe("unclear");
    apiRequest.mockResolvedValueOnce({ nope: 1 });
    expect(await pressPause("owner", "pause", "PAUSE", "Complaint check")).toBe("unclear");
  });
  it("maps each refusal to one plain outcome", async () => {
    const cases: [unknown, string][] = [
      [new ApiRequestError(422, "validation_error", "x"), "invalid"],
      [new ApiRequestError(422, "reason_required", "x"), "reason"],
      [new ApiRequestError(403, "not_staff", "x"), "not_owner"],
      [new ApiRequestError(404, "not_found", "x"), "off"],
      [new ApiRequestError(401, "unauthorized", "x"), "signed_out"],
      [new ApiRequestError(500, "internal", "x"), "failed"],
    ];
    for (const [error, outcome] of cases) {
      apiRequest.mockRejectedValueOnce(error);
      expect(await pressPause("owner", "pause", "PAUSE", "Complaint check")).toBe(outcome);
    }
  });
  it("the made-up console sends nothing", async () => {
    process.env.STAFF_CONSOLE = "mock";
    expect(await pressPause("owner", "pause", "PAUSE", "Complaint check")).toBe("paused");
    expect(apiRequest).not.toHaveBeenCalled();
  });
});

describe("the daily limit (PUT .../limits, owner only)", () => {
  it("a whole number from 1 to 10,000, or no platform limit", () => {
    expect(capFrom("20", false)).toBe(20);
    expect(capFrom(" 10000 ", false)).toBe(10000);
    expect(capFrom("", true)).toBeNull();
    for (const bad of ["", "0", "10001", "2.5", "-3", "twenty"]) expect(capFrom(bad, false), bad).toBeUndefined();
  });
  it("sends {daily_cap_default, reason}; a refusal is one plain outcome", async () => {
    expect(await setDailyCap("finance", "20", false, "Launch week")).toBe("not_owner");
    expect(await setDailyCap("owner", "0", false, "Launch week")).toBe("invalid");
    expect(await setDailyCap("owner", "20", false, "x")).toBe("reason");
    expect(apiRequest).not.toHaveBeenCalled();
    apiRequest.mockResolvedValueOnce({ daily_cap_default: 30 });
    expect(await setDailyCap("owner", "30", false, "Launch week")).toBe("cap_set");
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/telephony/outbound/limits", "tok", { method: "PUT", body: JSON.stringify({ daily_cap_default: 30, reason: "Launch week" }) });
    apiRequest.mockResolvedValueOnce({ daily_cap_default: null });
    expect(await setDailyCap("owner", "", true, "After launch week")).toBe("cap_removed");
    expect(JSON.parse(String((apiRequest.mock.calls[1] as [string, string, { body: string }])[2].body))).toEqual({ daily_cap_default: null, reason: "After launch week" });
    apiRequest.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await setDailyCap("owner", "30", false, "Launch week")).toBe("off");
  });
});
