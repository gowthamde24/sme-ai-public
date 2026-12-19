import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/app/staff/control-actions", () => ({ controlAction: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/businesses/x" }));
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { BusinessControls } from "@/components/v2/app/staff/BusinessControls";
import { HangUpCall } from "@/components/v2/app/staff/HangUpCall";
import { ApiRequestError } from "@/lib/api/client";

import { apiControl, parseControls, sampleControl, sampleControlsJson } from "./controls";
import { failureOf } from "./source";

const T = "00000000-0000-4000-8000-000000000001";
const U = "5a5a5a5a-0000-4000-8000-000000000001";
const C = "11111111-2222-4333-8444-555555555555";
const reason = (confirm?: string) => ({ code: "customer_asked", text: "The owner rang us about it", ...(confirm !== undefined ? { confirm } : {}) });
const errOf = (run: () => unknown) => {
  try {
    run();
    return null;
  } catch (e) {
    return (e as { code?: string }).code ?? "thrown";
  }
};
const none = () => null;
afterEach(() => {
  cleanup();
  apiRequest.mockReset();
});

describe("stop and revoke (C1's PR-7)", () => {
  it("sends the API's own routes and body", async () => {
    apiRequest.mockResolvedValue({ status: "ending" });
    await apiControl("tok", { kind: "call_hangup", tenantId: T, callId: C }, reason());
    await apiControl("tok", { kind: "sessions_end", tenantId: T, userId: U }, reason());
    await apiControl("tok", { kind: "calendar_revoke", tenantId: T, userId: U }, reason("REVOKE"));
    const b = (confirm?: string) => ({ method: "POST", body: JSON.stringify({ reason_code: "customer_asked", reason_text: "The owner rang us about it", ...(confirm ? { confirm } : {}) }) });
    expect(apiRequest.mock.calls).toEqual([
      [`/v1/admin/businesses/${T}/calls/${C}/hang-up`, "tok", b()],
      [`/v1/admin/businesses/${T}/people/${U}/sign-out`, "tok", b()],
      [`/v1/admin/businesses/${T}/calendar-feed/${U}/revoke`, "tok", b("REVOKE")],
    ]);
  });

  it("the sample refuses what the database refuses: hang-up and sign-out for owner and support, the calendar link for the owner with REVOKE", () => {
    const hang = { kind: "call_hangup", tenantId: T, callId: C } as const;
    const out = { kind: "sessions_end", tenantId: T, userId: U } as const;
    const cal = { kind: "calendar_revoke", tenantId: T, userId: U } as const;
    for (const role of ["owner", "support"]) {
      expect(errOf(() => sampleControl(hang, reason(), role, none)), role).toBeNull();
      expect(errOf(() => sampleControl(out, reason(), role, none)), role).toBeNull();
    }
    for (const role of ["finance", "viewer"]) {
      expect(errOf(() => sampleControl(hang, reason(), role, none)), role).toBe("forbidden");
      expect(errOf(() => sampleControl(out, reason(), role, none)), role).toBe("forbidden");
    }
    expect(errOf(() => sampleControl(cal, reason("REVOKE"), "support", none))).toBe("forbidden");
    expect(errOf(() => sampleControl(cal, reason("revoke"), "owner", none))).toBe("confirm_mismatch");
    expect(errOf(() => sampleControl(cal, reason("REVOKE"), "owner", none))).toBeNull();
  });

  it("the server action takes only ids the screen could have made", async () => {
    const { checkRequest } = await vi.importActual<typeof import("@/app/staff/control-actions")>("@/app/staff/control-actions");
    expect(await checkRequest({ kind: "call_hangup", tenantId: T, callId: C })).toEqual({ kind: "call_hangup", tenantId: T, callId: C });
    expect(await checkRequest({ kind: "call_hangup", tenantId: T, callId: "call-1" })).toBeNull();
    expect(await checkRequest({ kind: "sessions_end", tenantId: T, userId: "x" })).toBeNull();
    expect(await checkRequest({ kind: "calendar_revoke", tenantId: T, userId: U })).toEqual({ kind: "calendar_revoke", tenantId: T, userId: U });
  });

  it("409 call_not_here is its own closed word", () => {
    expect(failureOf(new ApiRequestError(409, "call_not_here", "x"))).toBe("call_not_here");
  });

  it("Hang up shows only for the staff Owner or Support, on a call that is still going", () => {
    const row = (state: string, endedAt: string | null, role: string) => {
      const { container } = render(<HangUpCall tenantId={T} callId={C} state={state} endedAt={endedAt} role={role} />);
      const has = container.querySelector('[data-part="hang-up"]') !== null;
      cleanup();
      return has;
    };
    expect(row("in_progress", null, "owner")).toBe(true);
    expect(row("in_progress", null, "support")).toBe(true);
    expect(row("in_progress", null, "finance")).toBe(false);
    expect(row("ringing", null, "owner")).toBe(false);
    expect(row("completed", null, "owner")).toBe(false);
    expect(row("in_progress", "2026-12-19T10:00:00Z", "owner")).toBe(false);
  });

  it("people: Sign out everywhere for Support and the Owner (the calendar link moved to the keys-and-links card)", () => {
    const c = parseControls(sampleControlsJson(T));
    const parts = (owner: boolean, support: boolean) => {
      const { container } = render(<BusinessControls c={c} owner={owner} support={support} />);
      const p = container.querySelector('[data-part="people"]') as HTMLElement;
      const got = { signOut: p.querySelectorAll('[data-part="sign-out"]').length, calendar: p.querySelectorAll('[data-part="calendar-revoke"]').length };
      cleanup();
      return got;
    };
    expect(parts(true, false)).toEqual({ signOut: 2, calendar: 0 });
    expect(parts(false, true)).toEqual({ signOut: 2, calendar: 0 });
    expect(parts(false, false)).toEqual({ signOut: 0, calendar: 0 });
  });
});

describe("keys and calendar links (C1's PR-7 access-items)", () => {
  it("reads keys and links (a bad row left out); Revoke only on an active key and Stop only on an active link, for the Owner", async () => {
    const { parseAccessItems, sampleAccessItemsJson } = await import("./access-items");
    const { AccessItemsCard } = await import("@/components/v2/app/staff/AccessItemsCard");
    const raw = sampleAccessItemsJson();
    const items = parseAccessItems({ ...raw, developer_keys: [...raw.developer_keys, { id: "bad" }] });
    expect(items.keys).toHaveLength(2);
    const { container } = render(<AccessItemsCard items={items} tenantId={T} owner />);
    expect(container.querySelectorAll('[data-part="key-revoke"]')).toHaveLength(1);
    expect(container.querySelectorAll('[data-part="calendar-revoke"]')).toHaveLength(1);
    expect(container.textContent).not.toMatch(/sk_live_[0-9a-z]{6,}/);
    cleanup();
    const sup = render(<AccessItemsCard items={items} tenantId={T} owner={false} />);
    expect(sup.container.querySelectorAll("[data-part='key-revoke'], [data-part='calendar-revoke']")).toHaveLength(0);
  });

  it("revoke a key: the route and REVOKE, the Owner only", async () => {
    apiRequest.mockResolvedValue({});
    const K = "9a000000-0000-4000-8000-000000000001";
    await apiControl("tok", { kind: "key_revoke", tenantId: T, keyId: K }, reason("REVOKE"));
    expect(apiRequest.mock.calls[0]![0]).toBe(`/v1/admin/businesses/${T}/developer/keys/${K}/revoke`);
    expect(errOf(() => sampleControl({ kind: "key_revoke", tenantId: T, keyId: K }, reason("REVOKE"), "support", none))).toBe("forbidden");
    expect(errOf(() => sampleControl({ kind: "key_revoke", tenantId: T, keyId: K }, reason("REVOKE"), "owner", none))).toBeNull();
  });
});
