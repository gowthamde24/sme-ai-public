import { afterEach, describe, expect, it, vi } from "vitest";

import { cleanQuery, parseSearch, searchCalls } from "./call-search";

const T = "11111111-1111-4111-8111-111111111111";
const C = "33333333-3333-4333-8333-333333333333";
afterEach(() => vi.unstubAllGlobals());
const HIT = { call_id: C, created_at: "2026-12-02T10:00:00Z", direction: "inbound", status: "completed", language: "te", duration_s: 74, contact_id: null, contact_name: "Ravi", matches: [{ i: 3, who: "caller", t: 21.4, text: "చీరలు కావాలి", text_en: "I want sarees" }], more_matches: 2 };

describe("Search inside calls (C1's calls-search.md)", () => {
  it("reads a page: the call, up to three lines (with the English), how many more lines, paging, limited", () => {
    const p = parseSearch({ items: [HIT], has_more: true, limited: false, next_offset: 10 });
    expect(p).toEqual({ items: [{ callId: C, createdAt: "2026-12-02T10:00:00Z", direction: "inbound", durationS: 74, language: "te", contactName: "Ravi", matches: [{ i: 3, who: "caller", text: "చీరలు కావాలి", textEn: "I want sarees" }], moreMatches: 2 }], hasMore: true, limited: false, nextOffset: 10 });
    expect(parseSearch({ items: [], has_more: false, limited: false, next_offset: null })).toEqual({ items: [], hasMore: false, limited: false, nextOffset: null });
  });
  it("a line the web cannot read is left out (never the whole page); a missing name, language or length is just null", () => {
    const p = parseSearch({ items: [{ ...HIT, contact_name: null, language: null, duration_s: null, direction: "weird", matches: [{ i: -1, who: "caller", text: "x" }, { i: 1, who: "robot", text: "x" }, { i: 2, who: "assistant", text: "ok", text_en: null }], more_matches: -3 }], has_more: false, limited: true, next_offset: null });
    expect(p.items[0]).toMatchObject({ contactName: null, language: null, durationS: null, direction: null, moreMatches: 0, matches: [{ i: 2, who: "assistant", text: "ok", textEn: null }] });
    expect(p.limited).toBe(true);
  });
  it("has_more without a next offset is not 'more' (nothing to ask for)", () => {
    expect(parseSearch({ items: [], has_more: true, limited: false, next_offset: null }).hasMore).toBe(false);
  });
  it("an answer that is not the contract is refused, never half read", () => {
    for (const bad of [null, [], {}, { items: "x", has_more: false }, { items: [{ ...HIT, call_id: "nope" }], has_more: false }, { items: [{ ...HIT, created_at: "x" }], has_more: false }, { items: [], has_more: "yes" }]) expect(() => parseSearch(bad)).toThrow();
  });
  it("the words are trimmed and joined by single spaces; under 2 letters, over 80 letters or over 6 words is refused before any request", () => {
    expect(cleanQuery("  silk   saree ")).toEqual({ ok: true, q: "silk saree" });
    expect(cleanQuery("a")).toEqual({ ok: false, error: "short" });
    expect(cleanQuery("   ")).toEqual({ ok: false, error: "short" });
    expect(cleanQuery(5)).toEqual({ ok: false, error: "short" });
    expect(cleanQuery("one two three four five six seven")).toEqual({ ok: false, error: "long" });
    expect(cleanQuery("x".repeat(81))).toEqual({ ok: false, error: "long" });
    expect(cleanQuery("చీర")).toEqual({ ok: true, q: "చీర" });
  });
  it("POSTs the words in the BODY (never the address), with the page size and offset", async () => {
    const f = vi.fn(async () => new Response(JSON.stringify({ items: [], has_more: false, limited: false, next_offset: null }), { status: 200, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", f);
    await searchCalls("tok", T, { q: "silk saree", who: "caller", direction: "outbound", offset: 10 });
    const [url, init] = f.mock.calls[0] as unknown as [string, { method: string; body: string }];
    expect(String(url)).toContain(`/v1/tenants/${T}/calls/search`);
    expect(String(url)).not.toContain("silk");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ q: "silk saree", who: "caller", direction: "outbound", limit: 10, offset: 10 });
  });
});
