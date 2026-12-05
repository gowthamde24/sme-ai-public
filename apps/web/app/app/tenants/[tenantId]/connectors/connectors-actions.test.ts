import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({
  pull: vi.fn(),
  tenant: vi.fn(),
  revalidate: vi.fn(),
  mode: "on" as string,
  start: vi.fn(),
  connect: vi.fn(),
  redirect: vi.fn((to: string) => {
    throw new Error(`redirect:${to}`);
  }),
}));
vi.mock("next/cache", () => ({ revalidatePath: (...a: unknown[]) => h.revalidate(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => h.redirect(to) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok-1" }) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => h.tenant(...a) }));
vi.mock("@/lib/screens/flag", async (orig) => ({ ...(await orig<typeof import("@/lib/screens/flag")>()), crmPushScreens: () => h.mode }));
vi.mock("@/lib/api/crm-oauth", async (orig) => ({ ...(await orig<typeof import("@/lib/api/crm-oauth")>()), startCrmConnect: (...a: unknown[]) => h.start(...a) }));
vi.mock("@/lib/api/crm-push", async (orig) => ({ ...(await orig<typeof import("@/lib/api/crm-push")>()), connect: (...a: unknown[]) => h.connect(...a), setPull: (...a: unknown[]) => h.pull(...a) }));

import { ApiAuthError, ApiContractError, ApiRequestError } from "@/lib/api/client";

import { finishOauthAction, pullAction, startOauthAction } from "./connectors-actions";

const T = "22222222-2222-4222-8222-222222222222";
beforeEach(() => {
  vi.clearAllMocks();
  h.mode = "on";
  h.tenant.mockResolvedValue({ role: "owner" });
  h.start.mockResolvedValue({ url: "https://accounts.zoho.com/oauth/v2/auth?x=1", expiresAt: "2026-12-05T10:00:00Z" });
  h.connect.mockResolvedValue({ id: "c" });
});

describe("Connect with Zoho / Salesforce: the moves of the card (Owner and Admin, behind CRM_PUSH_SCREENS)", () => {
  it("start answers the provider's sign-in address, with the person's own token; the test-account choice only for Salesforce", async () => {
    expect(await startOauthAction(T, "zoho_crm")).toEqual({ ok: true, url: "https://accounts.zoho.com/oauth/v2/auth?x=1" });
    expect(h.start).toHaveBeenCalledWith("tok-1", T, "zoho_crm", undefined);
    await startOauthAction(T, "salesforce", "sandbox");
    expect(h.start).toHaveBeenLastCalledWith("tok-1", T, "salesforce", "sandbox");
    await startOauthAction(T, "hubspot", "eu");
    expect(h.start).toHaveBeenLastCalledWith("tok-1", T, "hubspot", "eu");
    await startOauthAction(T, "pipedrive");
    expect(h.start).toHaveBeenLastCalledWith("tok-1", T, "pipedrive", undefined);
  });
  it("an Admin may; Sales and Viewer are refused before the API is asked; so is a screen that is off", async () => {
    h.tenant.mockResolvedValue({ role: "admin" });
    expect(await startOauthAction(T, "zoho_crm")).toMatchObject({ ok: true });
    for (const role of ["sales", "viewer"]) {
      h.tenant.mockResolvedValue({ role });
      expect(await startOauthAction(T, "zoho_crm")).toEqual({ ok: false, error: "forbidden" });
      expect(await finishOauthAction(T, "zoho_crm", "abc123DEF456")).toEqual({ ok: false, error: "forbidden" });
    }
    h.tenant.mockResolvedValue({ role: "owner" });
    h.mode = "off";
    expect(await startOauthAction(T, "zoho_crm")).toEqual({ ok: false, error: "other" });
    h.start.mockClear();
    expect(h.start).not.toHaveBeenCalled();
    expect(h.connect).not.toHaveBeenCalled();
  });
  it("a connector that is not ours, a made-up variant, or a ticket of the wrong shape is refused, nothing sent", async () => {
    expect(await startOauthAction(T, "freshsales")).toEqual({ ok: false, error: "other" });
    expect(await startOauthAction(T, "zoho_crm", "sandbox")).toEqual({ ok: false, error: "other" }); // a choice Zoho does not have
    expect(await startOauthAction(T, "hubspot", "sandbox")).toEqual({ ok: false, error: "other" });
    expect(await startOauthAction(T, "salesforce", "production")).toEqual({ ok: false, error: "other" });
    expect(await finishOauthAction(T, "freshsales", "abc123DEF456")).toEqual({ ok: false, error: "other" });
    expect(await finishOauthAction(T, "zoho_crm", "bad ticket!")).toEqual({ ok: false, error: "other" });
    expect(await finishOauthAction(T, "zoho_crm", 7)).toEqual({ ok: false, error: "other" });
    expect(h.start).not.toHaveBeenCalled();
    expect(h.connect).not.toHaveBeenCalled();
  });
  it("finish saves the ticket like a pasted key, with NO settings key at all (a Pipedrive sign-in names the company address itself), and refreshes the page", async () => {
    expect(await finishOauthAction(T, "salesforce", "abc123DEF456")).toEqual({ ok: true, connection: { id: "c" } });
    expect(h.connect).toHaveBeenCalledWith("tok-1", T, "salesforce", { credentials: { ticket: "abc123DEF456" } });
    expect(h.connect.mock.calls.at(-1)?.[3]).not.toHaveProperty("settings");
    expect(h.revalidate).toHaveBeenCalledWith(`/app/tenants/${T}/connectors`);
  });
  it("a refusal of the API is ONE closed word: second step, used or old ticket, not registered yet, too many tries", async () => {
    const cases: [ApiRequestError, string][] = [
      [new ApiRequestError(403, "mfa_required", "x"), "mfa"],
      [new ApiRequestError(422, "ticket_invalid", "x"), "ticket_invalid"],
      [new ApiRequestError(409, "needs_setup_by_us", "x"), "needs_setup"],
      [new ApiRequestError(429, "rate_limited", "x"), "rate_limited"],
      [new ApiRequestError(500, "boom", "x"), "other"],
    ];
    for (const [error, word] of cases) {
      h.connect.mockRejectedValueOnce(error);
      expect(await finishOauthAction(T, "zoho_crm", "abc123DEF456"), word).toEqual({ ok: false, error: word });
    }
    h.start.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await startOauthAction(T, "zoho_crm")).toEqual({ ok: false, error: "mfa", step: "api_403_mfa_required" });
  });
  it("a failure of the start names the step that failed, in one closed word and never a value: for small print on the card", async () => {
    h.start.mockRejectedValueOnce(new ApiContractError("authorize_url_missing"));
    expect(await startOauthAction(T, "zoho_crm")).toEqual({ ok: false, error: "other", step: "answer_authorize_url_missing" });
    h.start.mockRejectedValueOnce(new ApiRequestError(500, "boom", "x"));
    expect(await startOauthAction(T, "zoho_crm")).toEqual({ ok: false, error: "other", step: "api_500_boom" });
    h.start.mockRejectedValueOnce(new Error("socket hang up with a secret-looking value tok_123"));
    expect(await startOauthAction(T, "zoho_crm")).toEqual({ ok: false, error: "other", step: "network" });
  });
  it("a refused session is a rejected one: the error goes up (the page sends the person to sign in)", async () => {
    h.start.mockRejectedValueOnce(new ApiAuthError());
    await expect(startOauthAction(T, "zoho_crm")).rejects.toBeInstanceOf(ApiAuthError);
  });
  it("Salesforce 'my address is different': the choice and the pasted address go together and only together; a refused address is the plain 'host' sentence", async () => {
    await startOauthAction(T, "salesforce", "my_domain", "acme.my.salesforce.com");
    expect(h.start).toHaveBeenLastCalledWith("tok-1", T, "salesforce", "my_domain", "acme.my.salesforce.com");
    h.start.mockClear();
    expect(await startOauthAction(T, "salesforce", "my_domain")).toEqual({ ok: false, error: "host" }); // no address typed
    expect(await startOauthAction(T, "salesforce", "my_domain", "   ")).toEqual({ ok: false, error: "host" });
    expect(await startOauthAction(T, "salesforce", "my_domain", "x".repeat(400))).toEqual({ ok: false, error: "host" });
    expect(await startOauthAction(T, "salesforce", "sandbox", "acme.my.salesforce.com")).toEqual({ ok: false, error: "other" }); // an address with another choice
    expect(await startOauthAction(T, "salesforce", undefined, "acme.my.salesforce.com")).toEqual({ ok: false, error: "other" });
    expect(await startOauthAction(T, "zoho_crm", "my_domain", "acme.my.salesforce.com")).toEqual({ ok: false, error: "other" }); // not Zoho's choice
    expect(h.start).not.toHaveBeenCalled();
    const refused = new ApiRequestError(422, "validation_error", "x", undefined, undefined, undefined, { fields: ["host"] });
    h.start.mockRejectedValueOnce(refused);
    expect(await startOauthAction(T, "salesforce", "my_domain", "example.com")).toEqual({ ok: false, error: "host" });
  });
});

describe("Also bring new leads from <tool>: the switch (Owner or Admin, the API asks for the second factor)", () => {
  beforeEach(() => h.pull.mockResolvedValue({ id: "c", pull: { on: true } }));
  it("switches on with only-from-now by default, or with up to 30 days back; switching off sends no days; the card page is refreshed", async () => {
    expect(await pullAction(T, "zoho_crm", true)).toEqual({ ok: true, connection: { id: "c", pull: { on: true } } });
    expect(h.pull).toHaveBeenLastCalledWith("tok-1", T, "zoho_crm", { on: true, backDays: 0 });
    await pullAction(T, "zoho_crm", true, 30);
    expect(h.pull).toHaveBeenLastCalledWith("tok-1", T, "zoho_crm", { on: true, backDays: 30 });
    await pullAction(T, "zoho_crm", false, 30);
    expect(h.pull).toHaveBeenLastCalledWith("tok-1", T, "zoho_crm", { on: false, backDays: 0 });
    expect(h.revalidate).toHaveBeenCalledWith(`/app/tenants/${T}/connectors`);
  });
  it("Sales and Viewer are refused; a value that is not a plain boolean, a day count outside 0 to 30 or not whole, or a made-up tool is refused before the API is asked", async () => {
    for (const role of ["sales", "viewer"]) {
      h.tenant.mockResolvedValue({ role });
      expect(await pullAction(T, "zoho_crm", true)).toEqual({ ok: false, error: "forbidden" });
    }
    h.tenant.mockResolvedValue({ role: "admin" });
    for (const bad of [["zoho_crm", "true"], ["zoho_crm", 1], ["zoho_crm", true, 31], ["zoho_crm", true, -1], ["zoho_crm", true, 2.5], ["zoho_crm", true, "7"], ["Zoho CRM!", true]] as const) expect(await pullAction(T, bad[0], bad[1], bad[2]), JSON.stringify(bad)).toEqual({ ok: false, error: "other" });
    expect(h.pull).not.toHaveBeenCalled();
  });
  it("the second step missing is 'mfa'; a 404 (the API's switch is off or the tool cannot be read) is 'unavailable'", async () => {
    h.pull.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await pullAction(T, "zoho_crm", true)).toEqual({ ok: false, error: "mfa" });
    h.pull.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await pullAction(T, "zoho_crm", true)).toEqual({ ok: false, error: "unavailable" });
  });
});
