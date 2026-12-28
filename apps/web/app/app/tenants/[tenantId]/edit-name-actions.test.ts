import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ user: vi.fn(), tenant: vi.fn(), request: vi.fn(), revalidate: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => h.user() }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => h.tenant(...a), apiRequest: (...a: unknown[]) => h.request(...a) }));
vi.mock("next/cache", () => ({ revalidatePath: (...a: unknown[]) => h.revalidate(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { editCallerNameAction, editContactNameAction } from "./edit-name-actions";

const T = "66666666-6666-4666-8666-666666666666";
const K = "44444444-4444-4444-8444-444444444444";
const C = "33333333-3333-4333-8333-333333333333";
const L = "22222222-2222-4222-8222-222222222222";
const CALL = { id: C, direction: "inbound", state: "completed", live: false, who: "Suneeta", language: "te", created_at: "2026-11-12T05:00:00Z", elapsed_s: 126, outcome: null, category: null, summary_short: null, lead_id: null, sandbox: false, captured: { name: "Suneeta", visit_day: "Saturday" } };
const DONE = { summary: null, captured: {}, note: null, corrected_at: "2026-11-12T06:00:00Z" };
/** What was written: [method, path, body]. */
const writes = () => h.request.mock.calls.filter((c) => c[2]?.method).map((c) => [c[2].method, c[0], JSON.parse(c[2].body)]);
let call: Record<string, unknown>;

beforeEach(() => {
  call = CALL;
  h.user.mockReset().mockResolvedValue({ accessToken: "tok" });
  h.tenant.mockReset().mockResolvedValue({ role: "owner" });
  h.revalidate.mockReset();
  h.request.mockReset().mockImplementation(async (path: string, _t: string, init?: { method?: string }) => (path.endsWith("/correction") ? DONE : init?.method ? {} : path.includes("/leads/") ? { contact_id: K } : call));
});

describe("Edit name of a saved person", () => {
  it("sends only the name, tidied, and every screen of the workspace is read again", async () => {
    expect(await editContactNameAction(T, K, " సునీత  రెడ్డి ")).toEqual({ ok: true });
    expect(writes()).toEqual([["PATCH", `/v1/tenants/${T}/contacts/${K}`, { full_name: "సునీత రెడ్డి" }]]);
    expect(h.revalidate.mock.calls).toEqual([[`/app/tenants/${T}`, "layout"]]);
  });
  it.each(["admin", "sales"])("%s may", async (role) => {
    h.tenant.mockResolvedValue({ role });
    expect(await editContactNameAction(T, K, "Sunitha")).toEqual({ ok: true });
  });
  it("a viewer may not: nothing is written", async () => {
    h.tenant.mockResolvedValue({ role: "viewer" });
    expect(await editContactNameAction(T, K, "Sunitha")).toEqual({ ok: false, error: "forbidden" });
    expect(writes()).toEqual([]);
  });
  it.each([["", "empty"], ["123", "letters"], ["a".repeat(81), "long"], [null, "empty"]])("%s is refused before anything is asked", async (name, error) => {
    expect(await editContactNameAction(T, K, name as string)).toEqual({ ok: false, error });
    expect(h.user).not.toHaveBeenCalled();
  });
  it.each([[403, "forbidden"], [404, "gone"], [409, "gone"], [500, "down"]])("an answer %s is said as %s, and nothing is read again", async (status, error) => {
    h.request.mockRejectedValue(new ApiRequestError(status, "x", "server words"));
    expect(await editContactNameAction(T, K, "Sunitha")).toEqual({ ok: false, error });
    expect(h.revalidate).not.toHaveBeenCalled();
  });
  it("signed out: to the login page", async () => {
    h.request.mockRejectedValue(new ApiAuthError());
    await expect(editContactNameAction(T, K, "Sunitha")).rejects.toThrow("redirect:/login");
  });
});

describe("Edit name on a call", () => {
  it("the caller is saved: their own name changes, not only this call's", async () => {
    call = { ...CALL, contact_id: K };
    expect(await editCallerNameAction(T, C, "Sunitha")).toEqual({ ok: true });
    expect(writes()).toEqual([["PATCH", `/v1/tenants/${T}/contacts/${K}`, { full_name: "Sunitha" }]]);
  });
  it("an API that does not send the person yet: found through the call's lead", async () => {
    call = { ...CALL, lead_id: L };
    expect(await editCallerNameAction(T, C, "Sunitha")).toEqual({ ok: true });
    expect(writes()[0][1]).toBe(`/v1/tenants/${T}/contacts/${K}`);
  });
  it("nobody is saved: the call is corrected, and what was corrected on it before stays", async () => {
    call = { ...CALL, contact_id: null, correction: { ...DONE, captured: { visit_day: "Sunday", name: "Sunita" } } };
    expect(await editCallerNameAction(T, C, "Sunitha")).toEqual({ ok: true });
    expect(writes()).toEqual([["POST", `/v1/tenants/${T}/calls/${C}/correction`, { captured: { visit_day: "Sunday", name: "Sunitha" } }]]);
  });
  it("nothing corrected before: only the name", async () => {
    await editCallerNameAction(T, C, "Sunitha");
    expect(writes()[0][2]).toEqual({ captured: { name: "Sunitha" } });
  });
});
