import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiContractError, ApiRequestError } from "@/lib/api/client";

const requireUser = vi.fn();
const apiRequest = vi.fn();
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { changeSignupSettings, changesFrom, formValues, parseSettingsAnswer, parseSignupSettings, readSignup } from "./launch-settings";
import { parseLaunchState, sampleLaunchJson } from "./launch";

const SIGNUP = { phone_required: true, free_start_paise: 10000, email_only_paise: 3000, free_start_daily_cap: 100, email_only_daily_cap: 50, free_starts_today: 7 };
const PARSED = { phoneRequired: true, freeStartPaise: 10000, emailOnlyPaise: 3000, freeStartDailyCap: 100, emailOnlyDailyCap: 50, freeStartsToday: 7 };
const WAS = formValues(PARSED);
const keep = { ...process.env };

beforeEach(() => {
  vi.clearAllMocks();
  requireUser.mockResolvedValue({ id: "u1", email: "o@example.test", accessToken: "tok" });
  process.env.STAFF_CONSOLE = "1";
});
afterEach(() => {
  process.env = { ...keep };
});

describe("reading the sign-up settings (GET /v1/admin/launch)", () => {
  it("parses the six keys; free_starts_today may be null", () => {
    expect(parseSignupSettings(SIGNUP)).toEqual(PARSED);
    expect(parseSignupSettings({ ...SIGNUP, free_starts_today: null }).freeStartsToday).toBeNull();
  });
  it("with `signup`: the Launch state carries it", () => {
    expect(parseLaunchState({ ...sampleLaunchJson(), signup: SIGNUP }).signup).toEqual(PARSED);
  });
  it("without `signup` (today's production API): no settings, the rest of the state still parses", () => {
    const old: Record<string, unknown> = sampleLaunchJson();
    delete old.signup;
    const got = parseLaunchState(old);
    expect(got.signup).toBeNull();
    expect(got.preflight).toHaveLength(4);
  });
  it("a malformed `signup` is no settings (no card), never a broken Launch page", () => {
    for (const bad of [{ ...SIGNUP, phone_required: "yes" }, { ...SIGNUP, free_start_paise: null }, { ...SIGNUP, email_only_paise: -1 }, { ...SIGNUP, email_only_daily_cap: 1.5 }, "x", []]) {
      expect(readSignup(bad)).toBeNull();
      expect(parseLaunchState({ ...sampleLaunchJson(), signup: bad }).signup).toBeNull();
    }
  });
});

describe("the PUT answer", () => {
  it("is strict: {signup, changed}", () => {
    expect(parseSettingsAnswer({ signup: SIGNUP, changed: ["phone_required"] })).toEqual({ signup: PARSED, changed: ["phone_required"] });
    expect(() => parseSettingsAnswer({ signup: SIGNUP })).toThrow(ApiContractError);
    expect(() => parseSettingsAnswer({ signup: SIGNUP, changed: ["open"] })).toThrow(ApiContractError);
    expect(() => parseSettingsAnswer({ signup: { ...SIGNUP, phone_required: 1 }, changed: [] })).toThrow(ApiContractError);
  });
});

describe("only the changed fields", () => {
  it("compares each field with what the form started with; rupees become paise; caps are whole numbers", () => {
    expect(changesFrom(WAS, WAS)).toEqual({});
    expect(changesFrom({ ...WAS, phone_required: "false", email_only_paise: "30" }, WAS)).toEqual({ phone_required: false });
    expect(changesFrom({ ...WAS, email_only_paise: "45", email_only_daily_cap: "200" }, WAS)).toEqual({ email_only_paise: 4500, email_only_daily_cap: 200 });
    expect(changesFrom({ ...WAS, free_start_paise: "100.5" }, WAS)).toEqual({ free_start_paise: 10050 });
  });
  it("empty, negative, fractional caps or over the bounds is invalid", () => {
    for (const v of [{ email_only_paise: "" }, { email_only_paise: "-1" }, { email_only_paise: "1001" }, { free_start_paise: "1000001" }, { free_start_daily_cap: "2.5" }, { email_only_daily_cap: "100001" }, { phone_required: "maybe" }]) {
      expect(changesFrom({ ...WAS, ...v }, WAS)).toBe("invalid");
    }
  });
});

describe("saving (PUT /v1/admin/launch/signup-settings)", () => {
  const form = (values: Record<string, string>, confirm = "LAUNCH-SETTINGS", reason = "Launch day: no phone step") => ({ values: { ...WAS, ...values }, was: WAS, confirm, reason });
  it("checks the word, the reason and the values before asking the API", async () => {
    expect((await changeSignupSettings(form({ phone_required: "false" }, "LAUNCH"))).outcome).toBe("confirm_mismatch");
    expect((await changeSignupSettings(form({ phone_required: "false" }, "LAUNCH-SETTINGS", "x"))).outcome).toBe("reason");
    expect((await changeSignupSettings(form({ email_only_paise: "abc" }))).outcome).toBe("invalid");
    expect((await changeSignupSettings(form({}))).outcome).toBe("nothing");
    expect(apiRequest).not.toHaveBeenCalled();
  });
  it("sends the confirm word, the reason and only the changed settings; answers with the API's changed list", async () => {
    apiRequest.mockResolvedValueOnce({ signup: { ...SIGNUP, phone_required: false, email_only_daily_cap: 200 }, changed: ["email_only_daily_cap", "phone_required"] });
    const got = await changeSignupSettings(form({ phone_required: "false", email_only_daily_cap: "200" }));
    expect(got).toEqual({ outcome: "changed", changed: ["email_only_daily_cap", "phone_required"] });
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/launch/signup-settings", "tok", {
      method: "PUT",
      body: JSON.stringify({ confirm: "LAUNCH-SETTINGS", reason: "Launch day: no phone step", phone_required: false, email_only_daily_cap: 200 }),
    });
  });
  it("maps each refusal to one plain outcome", async () => {
    const cases: [unknown, string][] = [
      [new ApiRequestError(422, "validation_error", "x"), "invalid"],
      [new ApiRequestError(422, "confirm_mismatch", "x"), "confirm_mismatch"],
      [new ApiRequestError(422, "reason_required", "x"), "reason"],
      [new ApiRequestError(403, "not_staff", "x"), "not_owner"],
      [new ApiRequestError(403, "second_factor_required", "x"), "second_factor"],
      [new ApiRequestError(404, "not_found", "x"), "off"],
      [new ApiRequestError(401, "unauthorized", "x"), "signed_out"],
      [new ApiRequestError(500, "internal", "x"), "failed"],
    ];
    for (const [error, outcome] of cases) {
      apiRequest.mockRejectedValueOnce(error);
      expect(await changeSignupSettings(form({ free_start_daily_cap: "150" }))).toEqual({ outcome, changed: [] });
    }
    apiRequest.mockResolvedValueOnce({ unexpected: true });
    expect((await changeSignupSettings(form({ free_start_daily_cap: "150" }))).outcome).toBe("unclear");
  });
  it("the made-up console sends nothing and says what would change", async () => {
    process.env.STAFF_CONSOLE = "mock";
    expect(await changeSignupSettings(form({ email_only_paise: "40" }))).toEqual({ outcome: "changed", changed: ["email_only_paise"] });
    expect(apiRequest).not.toHaveBeenCalled();
  });
});
