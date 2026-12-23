import { afterEach, describe, expect, it, vi } from "vitest";

import { goalLength, goalProblem, isTestNumberId, refusedKey, refusedText, REFUSED_REASONS, REVIEW_REASONS } from "@/lib/calls/test-call";
import { callClock, callerNamed, capturedLabel, correctionBody, refuseGroup, refuseWhy, splitCalls, stagesDone, withBrand } from "@/lib/calls/view";

import { correctCall, getCall, getCallBrief, getCallCounts, parseCallCounts, hangUpCall, listCalls, markCallHandled, parseCallDetail, parseCallsPage, listTestNumbers, placeTestCall } from "./calls";

const T = "11111111-1111-4111-8111-111111111111";
const C = "33333333-3333-4333-8333-333333333333";
const L = "22222222-2222-4222-8222-222222222222";
afterEach(() => vi.unstubAllGlobals());
const stub = (body: unknown) => {
  const f = vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } }));
  vi.stubGlobal("fetch", f);
  return f;
};

describe("the calls a Needs-you card makes (C1's /calls)", () => {
  it("reads the lead and the short summary of a call, nothing else", async () => {
    stub({ id: C, lead_id: L, summary_short: "Wants to talk about a bulk order.", transcript: [{ who: "caller", text: "x" }] });
    expect(await getCallBrief("tok", T, C)).toEqual({ leadId: L, gist: "Wants to talk about a bulk order.", visitAt: null });
    stub({ id: C, lead_id: null, summary_short: null, captured: { visit_at: "2026-11-03T10:00:00+05:30" } });
    expect(await getCallBrief("tok", T, C)).toEqual({ leadId: null, gist: null, visitAt: "2026-11-03T10:00:00+05:30" });
    stub({ id: C, lead_id: null, summary_short: null, captured: { visit_at: "Tuesday" } });
    expect((await getCallBrief("tok", T, C)).visitAt).toBeNull();
  });
  it("refuses another call's body, and an id that is not one is never asked for", async () => {
    stub({ id: L });
    await expect(getCallBrief("tok", T, C)).rejects.toThrow();
    await expect(getCallBrief("tok", T, "../x")).rejects.toThrow();
  });
  it("marks a call handled with a POST to its own address", async () => {
    const f = stub({ call_id: C, handled_at: "2026-11-05T10:00:00Z" });
    await markCallHandled("tok", T, C);
    const [url, init] = (f.mock.calls as unknown as [string, RequestInit][])[0];
    expect(String(url)).toMatch(new RegExp(`/v1/tenants/${T}/calls/${C}/handled$`));
    expect(init.method).toBe("POST");
  });
});

// app v4 part 4: the Calls pages (docs/contracts/calls.md)
const ROW = { id: C, direction: "inbound", state: "completed", live: false, who: "Lakshmi", purpose: "inbound", language: "te", created_at: "2026-11-06T05:00:00Z", answered_at: "2026-11-06T05:00:05Z", ended_at: "2026-11-06T05:02:11Z", elapsed_s: 126, duration_s: 126, outcome: "positive", category: "visit_booked", summary_short: "Wants a red Kanchi silk, visiting Saturday", refuse_reason: null, lead_id: L, task_id: null, sandbox: true, simulated: false, ai_disclosed: true, recorded: false, cost_paise: 0, callback_at: null };
describe("the Calls pages' reads and moves", () => {
  it("reads the list, leaving out only a row with no usable id and keeping a call whose state it does not know as Needs a look; the cursor and the poll come along", async () => {
    const f = stub({ items: [ROW, { ...ROW, id: "not-a-uuid" }, { ...ROW, id: "44444444-4444-4444-8444-444444444444", state: "teleported" }, { ...ROW, id: "55555555-5555-4555-8555-555555555555", live: true, state: "in_progress", category: "made_up", lead_id: "../x" }], next_cursor: "2026-11-05T00:00:00Z", poll_after_s: 5 });
    const page = await listCalls("tok", T, "2026-11-06T00:00:00Z");
    expect(page.items.map((c) => c.id)).toEqual([C, "44444444-4444-4444-8444-444444444444", "55555555-5555-4555-8555-555555555555"]);
    expect(page.items[1]).toMatchObject({ state: "unknown" });
    expect(page.items[2]).toMatchObject({ live: true, category: null, leadId: null });
    expect(page.items[0]).toMatchObject({ who: "Lakshmi", elapsedS: 126, category: "visit_booked", sandbox: true, leadId: L });
    expect(page).toMatchObject({ nextCursor: "2026-11-05T00:00:00Z", pollAfterS: 5 });
    expect(String((f.mock.calls as unknown as [string][])[0][0])).toMatch(new RegExp(`/v1/tenants/${T}/calls\\?state=all&limit=50&cursor=2026-11-06T00%3A00%3A00Z$`));
    expect(() => parseCallsPage({ rows: [] })).toThrow();
  });
  it("knows the call category 'wrong_person' (owner decision 12 Nov 2026: the right number, someone the goal does not allow to hear its subject), and still reads an unknown word as 'no category'", async () => {
    stub({ items: [{ ...ROW, category: "wrong_person" }, { ...ROW, id: "66666666-6666-4666-8666-666666666666", category: "wrong_persn" }], next_cursor: null, poll_after_s: 5 });
    const page = await listCalls("tok", T);
    expect(page.items.map((c) => c.category)).toEqual(["wrong_person", null]);
  });
  it("reads one call: the summary, what was captured, the transcript (none for Sales) and the correction", async () => {
    stub({ ...ROW, summary: "Lakshmi wants a red Kanchi silk saree.", end_reason: "goodbye", captured: { visit_day: "Saturday", budget: 15000, "Bad Key": "x" }, transcript: [{ who: "caller", text: "అవును", t: 4.2 }, { who: "robot", text: "x" }], correction: { summary: "Wants two sarees.", captured: { visit_day: "Sunday" }, note: "Kanchi pattu means Kanchipuram silk", corrected_at: "2026-11-06T06:00:00Z" } });
    const call = await getCall("tok", T, C);
    expect(call.captured).toEqual({ visit_day: "Saturday", budget: "15000" });
    expect(call.transcript).toEqual([{ who: "caller", text: "అవును", t: 4.2, textEn: null }]);
    expect(call.correction).toEqual({ summary: "Wants two sarees.", captured: { visit_day: "Sunday" }, note: "Kanchi pattu means Kanchipuram silk", correctedAt: "2026-11-06T06:00:00Z" });
    stub({ ...ROW, transcript: null, correction: null });
    expect(await getCall("tok", T, C)).toMatchObject({ transcript: null, correction: null, captured: {} });
    stub({ ...ROW, id: L });
    await expect(getCall("tok", T, C)).rejects.toThrow(); // another call's body
  });
  it("a line's English (text_en) comes along; none when it is empty or the same line", async () => {
    stub({ ...ROW, transcript: [{ who: "caller", text: "అవును, కంచి పట్టు", t: 1, text_en: "Yes, Kanchi silk" }, { who: "assistant", text: "Hello!", t: 2, text_en: "Hello!" }, { who: "caller", text: "సరే", t: 3, text_en: " " }] });
    expect((await getCall("tok", T, C)).transcript!.map((l) => l.textEn)).toEqual(["Yes, Kanchi silk", null, null]);
  });
  it("Correct it and End call: POST to the call's own address", async () => {
    const f = stub({ summary: "Wants two sarees.", captured: {}, note: null, corrected_at: "2026-11-06T06:00:00Z" });
    expect(await correctCall("tok", T, C, { summary: "Wants two sarees." })).toMatchObject({ summary: "Wants two sarees.", correctedAt: "2026-11-06T06:00:00Z" });
    await hangUpCall("tok", T, C);
    const calls = f.mock.calls as unknown as [string, RequestInit][];
    expect(calls.map(([u, i]) => [String(u).replace(/^.*\/v1/, "/v1"), i.method])).toEqual([
      [`/v1/tenants/${T}/calls/${C}/correction`, "POST"],
      [`/v1/tenants/${T}/calls/${C}/hang-up`, "POST"],
    ]);
    expect(JSON.parse(String(calls[0][1].body))).toEqual({ summary: "Wants two sarees." });
    await expect(hangUpCall("tok", T, "../x")).rejects.toThrow();
  });
});

describe("the Calls pages' plain words", () => {
  it("says a refusal by its group; a closed word it does not know is one of the call rules", () => {
    expect(refuseGroup("outside_hours")).toBe("time");
    expect(refuseGroup("no_consent")).toBe("permission");
    expect(refuseGroup("minutes_cap")).toBe("limit");
    expect(refuseGroup("something_new")).toBe("rule");
    expect(refuseGroup(null)).toBe("rule");
    expect(refuseWhy("dnd")).toBe("dnd");
    expect(refuseWhy("dnd_unknown")).toBe("dnd");
    expect(refuseWhy("no_consent")).toBe("consent");
    expect(refuseWhy("suppressed")).toBe("permission");
    expect(refuseWhy("minutes_cap")).toBe("limit");
    expect(refuseWhy("daily_cap")).toBe("limit");
    expect(refuseWhy("outbound_paused_by_staff")).toBe("paused"); // the staff console's pause of all outgoing calls says its own reason, not "set up calling" (C1's #1534)
    expect(refuseGroup("outbound_paused_by_staff")).toBe("setup");
  });
  it("marks only the steps the customer's timeline shows (this live call is one)", () => {
    expect([...stagesDone(["arrival", "quote"], false)].sort()).toEqual(["enquiry", "quote"]);
    expect(stagesDone(["arrival"], true).has("call")).toBe(true);
    expect(stagesDone([], false).size).toBe(0);
  });
  it("live calls first; a clock; a key in words", () => {
    const rows = parseCallsPage({ items: [ROW, { ...ROW, id: "55555555-5555-4555-8555-555555555555", live: true }] }).items;
    expect(splitCalls(rows)).toMatchObject({ live: [{ live: true }], earlier: [{ id: C }] });
    expect(callClock(126)).toBe("02:06");
    expect(capturedLabel("visit_day")).toBe("Visit day");
  });
  it("a caller has a name only when the API gave one: \"New enquiry\", \"Caller ending 998\" and a bare number are not names", () => {
    expect(callerNamed("Lakshmi")).toBe(true);
    expect(callerNamed("Ravi Kumar")).toBe(true);
    for (const who of ["", "New enquiry", "new enquiry", "Caller ending 998", "+91 98480 22338", "098480 22338", null, undefined]) expect(callerNamed(who), String(who)).toBe(false);
  });
  it("a correction sends only what changed; nothing changed is nothing to send", () => {
    const before = { summary: "Wants a red saree.", captured: { visit_day: "Saturday", budget: "15000" }, note: "" };
    expect(correctionBody(before, before)).toBeNull();
    expect(correctionBody(before, { ...before, note: " Kanchi pattu means Kanchipuram silk " })).toEqual({ note: "Kanchi pattu means Kanchipuram silk" });
    expect(correctionBody(before, { ...before, captured: { visit_day: "Sunday", budget: "" } })).toEqual({ captured: { visit_day: "Sunday" } });
    expect(correctionBody(before, { ...before, summary: "" })).toEqual({ summary: "" });
  });
});

describe("the owner's test call (C1's PR #434, POST /calls/place)", () => {
  const GOOD = "Ask if they would like to visit the shop on Saturday to see the new silk sarees.";
  it("the goal is checked with the API's own rules before anything is asked", () => {
    expect(goalProblem(GOOD)).toBeNull();
    expect(goalProblem("  too short ")).toBe("short");
    expect(goalProblem("x".repeat(401))).toBe("long");
    expect(goalProblem("x".repeat(400))).toBeNull();
    expect(goalProblem("Ring me on 98480 22338 please")).toBe("number");
    expect(goalProblem("Ring me on 98-480-22-338 please")).toBe("number"); // spaces and hyphens are ignored, as the API does
    expect(goalProblem("Our shop opened in 2019 and has 12 staff members here")).toBeNull(); // short numbers are fine
    expect(goalProblem("Mail the owner at owner@example.in about silk")).toBe("email");
    expect(goalProblem("See https://example.in for the sarees")).toBe("link");
    expect(goalProblem("Look at www.example.in for the sarees")).toBe("link");
    expect(goalProblem("First line about silk\nsecond line about cotton")).toBe("line");
    expect(goalProblem("First line about silk\tsecond part here")).toBe("line");
    expect(goalProblem(`${GOOD}\n`)).toBeNull(); // a trailing new line is trimmed away, as the API trims it
    expect(goalProblem("౯౮౪౮౦౨౨౩౩౮ అని చెప్పండి దయచేసి")).toBe("number"); // Telugu digits count too (the API's \d is Unicode)
    expect(goalProblem("కొత్త పట్టు చీరలు చూడటానికి శనివారం రావాలా అని అడగండి")).toBeNull();
  });
  it("characters are counted as the API counts them (code points)", () => {
    expect(goalLength("  abc  ")).toBe(3);
    expect(goalLength("😀".repeat(400))).toBe(400);
    expect(goalProblem("😀".repeat(401))).toBe("long");
  });
  it("reads the form's default way of introducing itself when the API says (C1's #457), and ignores an odd one", async () => {
    stub({ items: [{ id: "a1b2c3d4e5f60718", masked: "+91 ••••• 90129", label: null }], default_introduce_as: { kind: "owner", text: "Gowtham" } });
    expect((await listTestNumbers("tok", T)).defaultIntroduceAs).toEqual({ kind: "owner", text: "Gowtham" });
    stub({ items: [], default_introduce_as: { kind: "business", text: null } });
    expect((await listTestNumbers("tok", T)).defaultIntroduceAs).toEqual({ kind: "business", text: null });
    stub({ items: [], default_introduce_as: { kind: "robot", text: "x" } });
    expect((await listTestNumbers("tok", T)).defaultIntroduceAs).toBeNull();
    stub({ items: [] });
    expect((await listTestNumbers("tok", T)).defaultIntroduceAs).toBeNull();
  });
  it("a phone is picked by the id of its masked entry (8 to 64 hex characters), never typed", () => {
    for (const ok of ["a1b2c3d4e5f60718", "0123456789abcdef", "abcdef12"]) expect(isTestNumberId(ok), ok).toBe(true);
    for (const bad of ["", "abc", "A1B2C3D4E5F60718", "+919848022338", "../x", "a1b2c3d4e5f60718 ", "x".repeat(65), null, 5]) expect(isTestNumberId(bad), String(bad)).toBe(false);
  });
  it("reads the masked list of test phones, nothing else; an entry that breaks the contract is left out", async () => {
    const f = stub({ items: [{ id: "a1b2c3d4e5f60718", masked: "+91 ••••• 90129", label: null }, { id: "bad id", masked: "+91 ••••• 11111", label: null }, { id: "0123456789abcdef", masked: "ring me <b>", label: null }, { id: "fedcba9876543210", masked: "+91 ••••• 22338", label: "Owner's phone" }] });
    expect(await listTestNumbers("tok", T)).toEqual({ items: [{ id: "a1b2c3d4e5f60718", masked: "+91 ••••• 90129", label: null }, { id: "fedcba9876543210", masked: "+91 ••••• 22338", label: "Owner's phone" }], defaultIntroduceAs: null });
    expect(String((f.mock.calls[0] as unknown as [string])[0])).toMatch(new RegExp(`/v1/tenants/${T}/calls/test-numbers$`));
    stub({ nothing: true });
    await expect(listTestNumbers("tok", T)).rejects.toThrow();
  });
  it("every closed word of the gate has its own sentence in the store; an unknown word has the calm one", async () => {
    const { default: store } = await import("@/i18n/strings/app.json");
    const dict = store as Record<string, { en: string; humanOnly?: boolean }>;
    for (const r of REFUSED_REASONS) {
      expect(refusedKey(r)).toBe(`tc.no.${r}`);
      expect(dict[`tc.no.${r}`]?.en, r).toMatch(/No call was made\./);
      expect(Boolean(dict[`tc.no.${r}`].humanOnly), r).toBe((REVIEW_REASONS as readonly string[]).includes(r)); // money, consent and privacy wait for review
    }
    for (const r of [null, undefined, "", "made_up", "constructor", "../x"]) expect(refusedKey(r)).toBe("tc.no.other");
    // C1's #1534: the staff pause names the product as {brand}, filled in on the screen (never a literal name in the store)
    expect(dict["tc.no.outbound_paused_by_staff"].en).toBe("{brand} has paused outgoing calls for now. No call was made. Try again later.");
    const w = Object.fromEntries(Object.entries(dict).map(([k, v]) => [k, v.en]));
    expect(refusedText(w, "outbound_paused_by_staff")).toBe("Stack19 has paused outgoing calls for now. No call was made. Try again later.");
    expect(refusedText(w, "made_up")).toBe(dict["tc.no.other"].en);
    expect(withBrand("Not called: {why}").replace("{why}", withBrand(dict["ph.why.paused" as keyof typeof dict]!.en))).toBe("Not called: Stack19 has paused outgoing calls for now");
    expect(dict["tc.no.other"].en).toMatch(/If it keeps happening, contact us\./);
  });
  it("POST /calls/place with the picked id, the language and the goal (never a typed number); the answer is the call's id", async () => {
    const f = stub({ call_id: C, state: "ringing" });
    expect(await placeTestCall("tok", T, { toId: "a1b2c3d4e5f60718", language: "te", goal: GOOD })).toEqual({ callId: C });
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(String(url)).toMatch(new RegExp(`/v1/tenants/${T}/calls/place$`));
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ to_id: "a1b2c3d4e5f60718", language: "te", goal: GOOD });
    const intro = stub({ call_id: C, state: "ringing" }); // "Introduce as" for this call only (C1, 11 Nov): sent only when chosen, never a number
    await placeTestCall("tok", T, { toId: "a1b2c3d4e5f60718", language: "te", goal: GOOD, introduceAs: { kind: "owner", text: "Gowtham" } });
    expect(JSON.parse(String((intro.mock.calls[0] as unknown as [string, RequestInit])[1].body))).toEqual({ to_id: "a1b2c3d4e5f60718", language: "te", goal: GOOD, introduce_as: { kind: "owner", text: "Gowtham" } });
    await placeTestCall("tok", T, { toId: "a1b2c3d4e5f60718", language: "te", goal: GOOD, introduceAs: { kind: "business", text: null } });
    expect(JSON.parse(String((intro.mock.calls[1] as unknown as [string, RequestInit])[1].body)).introduce_as).toEqual({ kind: "business", text: null });
    const tone = stub({ call_id: C, state: "ringing" }); // the tone (owner, 11 Nov; C1 adds the field): sent only when given
    await placeTestCall("tok", T, { toId: "a1b2c3d4e5f60718", language: "te", goal: GOOD, tone: "casual" });
    expect(JSON.parse(String((tone.mock.calls[0] as unknown as [string, RequestInit])[1].body))).toEqual({ to_id: "a1b2c3d4e5f60718", language: "te", goal: GOOD, tone: "casual" });
    await placeTestCall("tok", T, { toId: "a1b2c3d4e5f60718", language: "te", goal: GOOD });
    expect("tone" in JSON.parse(String((tone.mock.calls[1] as unknown as [string, RequestInit])[1].body))).toBe(false);
    const line = stub({ call_id: C, state: "ringing" }); // the line check: no goal is sent at all, and the language is English whatever was passed
    expect(await placeTestCall("tok", T, { toId: "a1b2c3d4e5f60718", language: "te", goal: null })).toEqual({ callId: C });
    expect(JSON.parse(String((line.mock.calls[0] as unknown as [string, RequestInit])[1].body))).toEqual({ to_id: "a1b2c3d4e5f60718", language: "en" });
    stub({ call_id: "../x", state: "ringing" });
    await expect(placeTestCall("tok", T, { toId: "a1b2c3d4e5f60718", language: "en", goal: GOOD })).rejects.toThrow();
    stub({ call_id: C, state: "queued" });
    await expect(placeTestCall("tok", T, { toId: "a1b2c3d4e5f60718", language: "en", goal: GOOD })).rejects.toThrow();
  });
});

describe("outcome_code (C1, 26 Nov 2026)", () => {
  it("is kept when it is a closed lower-case word and dropped otherwise (an API that does not send it leaves null)", () => {
    const page = (code: unknown) => parseCallsPage({ items: [{ ...ROW, outcome_sentence: "Visit booked", outcome_code: code }], next_cursor: null, poll_after_s: 5 } as never).items[0].outcomeCode;
    expect(page("category_visit_booked")).toBe("category_visit_booked");
    expect(page(undefined)).toBeNull();
    for (const bad of ["Visit booked", "../x", 5, "", "A_B"]) expect(page(bad), String(bad)).toBeNull();
  });
});

describe("test_call and quick_hangup (C1 #1709, app audit items 17 and 18)", () => {
  const one = (extra: Record<string, unknown>) => parseCallsPage({ items: [{ ...ROW, ...extra }], next_cursor: null, poll_after_s: 5 } as never).items[0];
  it("true is read as true; false, another type or missing (an older API) is false", () => {
    expect(one({ test_call: true, quick_hangup: true })).toMatchObject({ testCall: true, quickHangup: true });
    for (const v of [false, "true", 1, null]) expect(one({ test_call: v, quick_hangup: v })).toMatchObject({ testCall: false, quickHangup: false });
    expect(one({})).toMatchObject({ testCall: false, quickHangup: false });
  });
  it("the call detail reads them too", () => {
    expect(parseCallDetail({ ...ROW, test_call: true, quick_hangup: true, captured: {}, transcript: null }, C)).toMatchObject({ testCall: true, quickHangup: true });
  });
});

describe("the Calls tabs (C1's /calls?bucket= and /calls/counts)", () => {
  const COUNTS = { buckets: { all: 8, incoming: 2, outgoing: 6, missed: 1, test: 1, other: 2 }, statuses: { completed: 4, asked_person: 0, cut_short: 0, transferred: 0, no_answer: 4, rejected: 0, spam: 0, live: 0 } };
  it("reads the counts of every tab and status", () => {
    expect(parseCallCounts(COUNTS)).toEqual(COUNTS);
  });
  it("refuses a body that is not the contract's shape (a missing tab, a negative or fractional count, a string)", () => {
    expect(() => parseCallCounts(null)).toThrow();
    expect(() => parseCallCounts({ buckets: { ...COUNTS.buckets, test: undefined }, statuses: COUNTS.statuses })).toThrow();
    expect(() => parseCallCounts({ buckets: { ...COUNTS.buckets, all: -1 }, statuses: COUNTS.statuses })).toThrow();
    expect(() => parseCallCounts({ buckets: { ...COUNTS.buckets, all: 1.5 }, statuses: COUNTS.statuses })).toThrow();
    expect(() => parseCallCounts({ buckets: { ...COUNTS.buckets, all: "8" }, statuses: COUNTS.statuses })).toThrow();
    expect(() => parseCallCounts({ buckets: COUNTS.buckets })).toThrow();
  });
  it("reads an older API's counts, without the two new words, as zero of each; a wrong number is still refused", () => {
    const older = Object.fromEntries(Object.entries(COUNTS.statuses).filter(([k]) => k !== "asked_person" && k !== "cut_short"));
    expect(parseCallCounts({ buckets: COUNTS.buckets, statuses: older }).statuses).toEqual({ ...older, asked_person: 0, cut_short: 0 });
    expect(() => parseCallCounts({ buckets: COUNTS.buckets, statuses: { ...older, cut_short: -1 } })).toThrow();
  });
  it("asks /calls/counts with the person's token", async () => {
    const f = stub(COUNTS);
    expect(await getCallCounts("tok", T)).toEqual(COUNTS);
    expect(String((f.mock.calls[0] as unknown[])[0])).toContain(`/v1/tenants/${T}/calls/counts`);
  });
  it("sends the tab to the list (All is the default and is not sent), and refuses a word that is not a tab", async () => {
    const f = stub({ items: [], next_cursor: null, poll_after_s: 5 });
    await listCalls("tok", T, null, "missed");
    expect(String((f.mock.calls[0] as unknown[])[0])).toContain("bucket=missed");
    await listCalls("tok", T, null, "all");
    expect(String((f.mock.calls[1] as unknown[])[0])).not.toContain("bucket");
    await listCalls("tok", T, null, "x&y=1" as never);
    expect(String((f.mock.calls[2] as unknown[])[0])).not.toContain("bucket");
  });
});
