import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/app/staff/ops-actions", () => ({ addNoteAction: Object.assign(async () => undefined, { bind: () => async () => undefined }) }));

import { BusinessNotes } from "@/components/v2/app/staff/BusinessNotes";

import { parseAlerts, parseAudit, parseHookFailures, parseNotes, sampleAlertsJson, sampleAuditJson, sampleNotesJson } from "./ops";

const T = "e00d4db1-2c99-46a9-a273-07b9b9ff764c";

describe("the answers of the APIs that had no screen (real shapes)", () => {
  it("alerts: severity warn | over; one odd alert never hides the others (an unknown severity reads as warn, an unreadable row is left out)", () => {
    const a = parseAlerts({ items: [{ id: "a0a0a0a0-0000-4000-8000-000000000001", kind: "wallet_low", severity: "warn", title: "Low", detail: null, created_at: "2026-12-13T01:00:00+00:00", acknowledged: false }] });
    expect(a[0]).toMatchObject({ severity: "warn", acknowledged: false, detail: null });
    const [first, second] = sampleAlertsJson(new Date(), true).items;
    expect(parseAlerts({ items: [{ ...first, severity: "fire" }] })[0]?.severity).toBe("warn");
    expect(parseAlerts({ items: [{ ...first, title: null }, second] }).map((x) => x.id)).toEqual([second.id]);
    expect(() => parseAlerts({ items: "nope" })).toThrow();
  });
  it("webhook failures (supabase 992300): events, dead in 7 days, the last error", () => {
    const h = parseHookFailures({ items: [{ tenant_id: T, business_name: "Demo", endpoint_id: "e1", failing_since: "2026-12-11T00:00:00+00:00", events: ["lead.created"], dead_7d: 3, last_error: "timeout", last_status_code: 502 }] });
    expect(h[0]).toMatchObject({ dead7d: 3, lastStatus: 502, events: ["lead.created"] });
  });
  it("audit log and notes", () => {
    const p = parseAudit(sampleAuditJson(new Date()));
    expect(p.items[2]).toMatchObject({ action: "goodwill_credit", customerVisible: true, reasonText: "Charged twice for one call" });
    expect(parseNotes(sampleNotesJson(new Date()))[0]?.staff).toBe("Gowtham");
  });
});

describe("notes on a business", () => {
  it("are a list and a plain form (no script), never shown to the business", () => {
    const html = renderToStaticMarkup(<BusinessNotes notes={parseNotes(sampleNotesJson(new Date()))} tenantId={T} access="mock-access-1" done={false} failed={false} />);
    expect(html).toContain('data-part="note-form"');
    expect(html).toContain('name="body"');
    expect(html).toContain("Never shown to the business");
    expect(html).toContain("Owner prefers Telugu");
  });
});

describe("search by the owner's e-mail", () => {
  it("puts the businesses found by e-mail first, each once", async () => {
    vi.resetModules();
    vi.doMock("@/lib/staff/api", async (orig) => ({
      ...(await orig<typeof import("@/lib/staff/api")>()),
      apiSearch: async () => ({ businesses: [{ tenantId: "1", name: "A", town: "", planName: "", status: "live", balanceText: "", lastActivityAt: null }, { tenantId: "2", name: "B", town: "", planName: "", status: "live", balanceText: "", lastActivityAt: null }], invoices: [], tickets: [] }),
      apiByEmail: async () => [{ tenantId: "2", name: "B", town: "", planName: "", status: "live", balanceText: "", lastActivityAt: null }],
    }));
    const { makeSource } = await import("./source");
    const src = makeSource("on", "tok", "owner");
    const got = await src.search("owner@example.test");
    expect(got.ok && got.data.businesses.map((b) => b.tenantId)).toEqual(["2", "1"]);
    const plain = await src.search("Sample");
    expect(plain.ok && plain.data.businesses.map((b) => b.tenantId)).toEqual(["1", "2"]);
  });
});

describe("a new ticket's business comes from the address, never the form (test/workspace-scope.test.ts)", () => {
  it("a tenant_id put into the form is ignored: the ticket goes to the business bound from the address", async () => {
    vi.resetModules();
    vi.doUnmock("@/app/staff/ops-actions");
    const made = vi.fn(async () => "f0f0f0f0-0000-4000-8000-000000000001");
    vi.doMock("@/lib/staff/ops", async (orig) => ({ ...(await orig<typeof import("./ops")>()), apiNewTicket: made }));
    vi.doMock("@/lib/staff/load", () => ({ staffSource: async () => ({ mock: false, role: "owner" }) }));
    vi.doMock("@/lib/screens/flag", async (orig) => ({ ...(await orig<typeof import("@/lib/screens/flag")>()), staffConsole: () => "on" }));
    vi.doMock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
    const redirects: string[] = [];
    vi.doMock("next/navigation", () => ({ redirect: (to: string) => { redirects.push(to); throw new Error("NEXT_REDIRECT"); } }));
    const { newTicketAction } = await import("@/app/staff/ops-actions");
    const form = new FormData();
    form.set("tenant_id", "99999999-9999-4999-8999-999999999999");
    form.set("subject", "Calls cut after 10 seconds");
    form.set("channel", "phone");
    form.set("priority", "urgent");
    await expect(newTicketAction(T, form)).rejects.toThrow("NEXT_REDIRECT");
    expect(made).toHaveBeenCalledWith("tok", { tenantId: T, subject: "Calls cut after 10 seconds", channel: "phone", priority: "urgent" });
    expect(redirects).toEqual(["/staff/support/f0f0f0f0-0000-4000-8000-000000000001"]);
  });
});

describe("the provider-expiry alert in plain words (console walk, 21 Dec 2026)", () => {
  it("names the thing, not the database's word; any other title is kept", async () => {
    const { plainAlertTitle } = await import("./ops");
    expect(plainAlertTitle("A provider did expires in 5 days")).toBe("A phone number expires in 5 days");
    expect(plainAlertTitle("A provider channel has expired")).toBe("A calling channel has expired");
    expect(plainAlertTitle("A provider did something else")).toBe("A provider did something else");
  });
});
