import { describe, expect, it } from "vitest";

import { parseFunnel, parseHealth, parseSignups, parseSupportNumbers, parseUsage, parseUsageDaily, withDaily } from "./analysis";
import { parseContacts } from "./contacts";
import { parseEarlyAccess } from "./early-access";

/**
 * The answers exactly as C1's API sends them on staging (13 Dec 2026: supabase 998010 / 998020 and app/admin/plus.py), so a field the page reads differently fails HERE and not on the owner's screen (the Sign-ups page
 * broke on `reached`, which the database sends as "yes" | "no" | "unknown").
 */
const T = "e00d4db1-2c99-46a9-a273-07b9b9ff764c";
const REAL = {
  signups: {
    period_from: "2026-11-14", period_to: "2026-12-13", total: 3,
    days: [{ day: "2026-12-13", count: 2 }, { day: "2026-12-12", count: 1 }],
    by_language: [{ key: "en", count: 2 }, { key: "te", count: 1 }],
    by_business_type: [{ key: "textiles", count: 2 }, { key: "other", count: 1 }],
    by_source: [],
    ad_tick: { yes: 0, no: 3 },
    reached: { yes: 1, no: 0, unknown: 2 },
    set_up: { yes: 0, no: 3 },
    items: [
      { id: "11111111-1111-4111-8111-111111111111", created_at: "2026-12-13T01:47:10.123456+00:00", name: "Console Rehearsal Textiles (test)", business_type: "textiles", city: "Anantapur", language: "en", source: null, ad_tick: false, status: "new", reached: "unknown", set_up: false },
      { id: "22222222-2222-4222-8222-222222222222", created_at: "2026-12-12T09:00:00+00:00", name: "B", business_type: "other", city: "X", language: "te", source: null, ad_tick: false, status: "reached", reached: "yes", set_up: false },
      { id: "33333333-3333-4333-8333-333333333333", created_at: "2026-12-11T09:00:00+00:00", name: "C", business_type: "other", city: "Y", language: "en", source: null, ad_tick: false, status: "closed", reached: "no", set_up: false },
    ],
  },
  signupsViewer: { period_from: "2026-11-14", period_to: "2026-12-13", total: 0, days: [], by_language: [], by_business_type: [], by_source: [], ad_tick: { yes: 0, no: 0 }, reached: { yes: 0, no: 0, unknown: 0 }, set_up: { yes: 0, no: 0 }, items: [] },
  funnel: { days: [{ day: "2026-12-13", signups: 2, signups_with_tick: 0 }], totals: { signups: 2, signups_with_tick: 0 } },
  usage: {
    period_from: "2026-11-14", period_to: "2026-12-13", costs_recorded_since: "2026-11-13T00:00:00Z",
    totals: { revenue_paise: 0, cost_paise: 1234, margin_paise: -1234, margin_percent: null, revenue_text: "₹0", cost_text: "₹12", margin_text: "−₹12" },
    providers: [{ provider: "cartesia", role: "voice", cost_paise: 1234, cost_text: "₹12", units: { characters: 900.0 } }],
    businesses: [{ tenant_id: T, name: "Demo textiles", demo: true, revenue_paise: 0, cost_paise: 1234, margin_paise: -1234, negative_margin: true, minutes: 2.5, messages_sent: 0, lead_searches: 0 }],
  },
  usageDaily: {
    by_day: [{ day: "2026-12-13", calls: 3, minutes: 2.5, cost_paise: 1234, cost_text: "₹12", providers: [{ provider: "cartesia", cost_paise: 1234, cost_text: "₹12" }] }],
    per_minute: { rate_paise: 500, rate_text: "₹5", minutes: 2.5, cost_paise: 494, cost_text: "₹4.94", margin_paise: 6, margin_text: "₹0.06" },
    calls_by_business: [{ tenant_id: T, name: "Demo textiles", calls: 3, minutes: 2.5 }],
    costs_recorded_since: "2026-11-13T00:00:00Z",
  },
  usageDailyEmpty: { by_day: [], per_minute: { rate_paise: 500, rate_text: "₹5", minutes: 0, cost_paise: null, cost_text: null, margin_paise: null, margin_text: null }, calls_by_business: [], costs_recorded_since: null },
  health: {
    quiet_7d: [{ tenant_id: T, name: "Demo textiles", kind: "quiet", value: 7, since: "2026-12-02T10:00:00+00:00", detail_text: "No calls since 2 Dec" }],
    low_credit: [{ tenant_id: T, name: "Demo textiles", kind: "low_credit", value: 4000, since: null, detail_text: "₹40 left" }],
    paused: [],
    failed_payments: [],
  },
  support: { open: 1, waiting: 0, closed: 0, first_reply_minutes: null, days: [{ day: "2026-12-13", opened: 1, closed: 0 }], by_business: [{ tenant_id: T, name: "Demo textiles", tickets: 1, open: 1 }] },
  supportWithReplies: { open: 1, waiting: 2, closed: 4, first_reply_minutes: { median: 41.5, p90: 190.0 }, days: [], by_business: [] },
  contacts: { items: [{ id: "44444444-4444-4444-8444-444444444444", reference: "TQ-ABCDEFGH", name: "Visitor", phone: "+91 98xxxxxx10", email: null, business_kind: "textiles", topic: "textiles", language: null, preview: "We sell sarees", status: "new", created_at: "2026-12-13T01:00:00+00:00", last_action_at: null, ticket_id: null, handled_by: null, call_ok: true, good_time: "morning", sells: "We sell sarees" }], counts: { new: 1, replied: 0, closed: 0 }, next_cursor: null },
  early: { items: [{ id: "11111111-1111-4111-8111-111111111111", name: "Console Rehearsal Textiles (test)", business_type: "textiles", city: "Anantapur", language: "en", created_at: "2026-12-13T01:47:10+00:00", hello_sent: true, status: "new" }], next_cursor: null, total: 1, hello_pending: 0, by_business_type: [{ key: "textiles", count: 1 }], by_language: [{ key: "en", count: 1 }] },
};

describe("C1's real answers read on every staff page", () => {
  it("Sign-ups: reached as yes / no / unknown; a viewer's answer with no rows", () => {
    const s = parseSignups(REAL.signups);
    expect(s.items.map((r) => r.reached)).toEqual([null, true, false]);
    expect(parseSignups(REAL.signupsViewer).items).toEqual([]);
    expect(() => parseSignups({ ...REAL.signups, items: [{ ...REAL.signups.items[0], reached: "maybe" }] })).toThrow(/reached/);
  });
  it("Funnel, Usage (with and without the daily part, and with no minutes), Health, Support numbers", () => {
    expect(parseFunnel(REAL.funnel).totals.signups).toBe(2);
    const u = withDaily(parseUsage(REAL.usage), parseUsageDaily(REAL.usageDaily));
    expect(u.byDay?.[0]?.calls).toBe(3);
    expect(u.perMinute?.marginPaise).toBe(6);
    expect(u.businesses[0]?.calls).toBe(3);
    expect(withDaily(parseUsage(REAL.usage), parseUsageDaily(REAL.usageDailyEmpty)).perMinute).toBeNull();
    expect(parseHealth(REAL.health).lowCredit[0]?.detail).toBe("₹40 left");
    expect(parseSupportNumbers(REAL.support).firstReply).toBeNull();
    expect(parseSupportNumbers(REAL.supportWithReplies).firstReply).toEqual({ median: 41.5, p90: 190 });
  });
  it("Contact requests and Early access lists with C1's new fields", () => {
    expect(parseContacts(REAL.contacts)[0]?.reference).toBe("TQ-ABCDEFGH");
    expect(parseEarlyAccess(REAL.early).items[0]?.status).toBe("new");
  });
});
