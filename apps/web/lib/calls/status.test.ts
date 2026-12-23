import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { parseCallRow, type CallRow } from "@/lib/api/calls";

import { byStatus, callsHref, inRange, lineOptions, matchesSearch, narrow, parseCallsQuery, startOfIndiaDay } from "./filter";
import { STATUS_ORDER, callSentence, callStatus, pillTone, sentenceText, statusCounts } from "./status";

const ID = "99999999-9999-4999-8999-9999999999";
let n = 0;
const row = (over: Record<string, unknown> = {}): CallRow =>
  parseCallRow({ id: `${ID}${String(10 + n++)}`, direction: "inbound", state: "completed", live: false, who: "Priya Rao", created_at: "2026-11-12T09:00:00Z", elapsed_s: 90, outcome: "positive", category: "interested", summary_short: null, ...over }) as CallRow;
const why = (r: string | null) => (r ? `why:${r}` : "");
const W = { "ph.refused": "Not called: {why}.", "outcome.cat.visit_booked": "Visit booked", "outcome.cat.visit_asked": "Visit asked for", "outcome.cat.interested": "Interested", "outcome.result.positive": "Went well", "ph.state.no_answer": "No answer" };

describe("the status of a call (C1's status wins; otherwise it is derived)", () => {
  it("uses the API's status when it sends one", () => {
    expect(callStatus(row({ status: "spam" }))).toBe("spam");
    expect(callStatus(row({ status: "bogus" }))).toBe("completed"); // an unknown word is ignored, then derived
  });
  it("derives each status from state, refuse reason and end reason (cut_short is never guessed)", () => {
    expect(callStatus(row({ state: "in_progress", live: true }))).toBe("live");
    expect(callStatus(row({ state: "ringing", live: true }))).toBe("live");
    expect(callStatus(row({ state: "refused", refuse_reason: "outside_hours" }))).toBe("rejected");
    expect(callStatus(row({ state: "refused", refuse_reason: "blocked_caller" }))).toBe("spam");
    expect(callStatus(row({ end_reason: "handover" }))).toBe("asked_person"); // nobody is transferred: the team calls back
    expect(callStatus(row({}))).toBe("completed");
    for (const state of ["no_answer", "busy", "voicemail", "failed", "cancelled", "queued"]) expect(callStatus(row({ state, outcome: null, category: null })), state).toBe("no_answer");
  });
  it("counts every status (zeros included) and the total", () => {
    const rows = [row({}), row({}), row({ state: "no_answer" }), row({ state: "refused" }), row({ state: "in_progress", live: true })];
    expect(statusCounts(rows)).toEqual({ all: 5, completed: 2, asked_person: 0, cut_short: 0, transferred: 0, no_answer: 1, rejected: 1, spam: 0, live: 1 });
    expect(Object.keys(statusCounts([])).sort()).toEqual(["all", ...STATUS_ORDER, "transferred"].sort()); // read from an older API, no chip
  });
});

describe("asked for a person, and ended early (C1's words of 1 Dec 2026)", () => {
  it("takes the API's two new words as they are", () => {
    expect(callStatus(row({ status: "asked_person", end_reason: "handover" }))).toBe("asked_person");
    expect(callStatus(row({ status: "cut_short" }))).toBe("cut_short");
  });
  it("reads an older API's `transferred` for a request for a person as asked_person: nothing was transferred", () => {
    expect(callStatus(row({ status: "transferred", outcome_code: "handover" }))).toBe("asked_person"); // the list: it has no end_reason
    expect(callStatus(row({ status: "transferred", end_reason: "handover" }))).toBe("asked_person"); // the call's page
    expect(callStatus(row({ status: "transferred" }))).toBe("transferred"); // anything else is left as the API says
    expect(callStatus(row({ status: "completed", end_reason: "handover" }))).toBe("completed"); // any other API word still wins
  });
  it("a call the API marks quick_hangup (C1 #1709, item 18) is never Completed here: it is counted and filtered as Ended early; missing (an older API) = as before", () => {
    expect(callStatus(row({ status: "completed", quick_hangup: true }))).toBe("cut_short");
    expect(callStatus(row({ quick_hangup: true }))).toBe("cut_short"); // no API status: derived from the state
    expect(callStatus(row({ status: "asked_person", end_reason: "handover", quick_hangup: true }))).toBe("asked_person"); // only Completed moves
    expect(callStatus(row({ status: "completed" }))).toBe("completed");
    expect(callStatus(row({ status: "completed", quick_hangup: "yes" }))).toBe("completed");
    const counts = statusCounts([row({ status: "completed", quick_hangup: true }), row({ status: "completed" })]);
    expect([counts.completed, counts.cut_short]).toEqual([1, 1]);
  });
  it("its sentence is the API's code worded: 'Hung up at once' (oc.quick_hangup in all four languages)", () => {
    const c = row({ status: "completed", quick_hangup: true, outcome_sentence: "Hung up at once", outcome_code: "quick_hangup" });
    expect(sentenceText(callSentence(c), { "oc.quick_hangup": "వెంటనే కాల్ కట్ చేశారు" }, why)).toBe("వెంటనే కాల్ కట్ చేశారు");
    for (const lang of ["en", "te", "hi", "kn"] as const) expect(appDict(lang)["oc.quick_hangup"], lang).toBeTruthy();
    expect(appDict("en")["oc.quick_hangup"]).toBe("Hung up at once");
  });
  it("a request somebody has called back keeps its word but stops looking like work to do", () => {
    expect(pillTone("asked_person", "asked_person")).toBe("asked_person");
    expect(pillTone("asked_person", "handover")).toBe("asked_person");
    expect(pillTone("asked_person", "asked_person_done")).toBe("no_answer");
    expect(pillTone("completed", "asked_person_done")).toBe("completed");
  });
  it("has no chip for transferred; an old address with it still reads (and shows nothing)", () => {
    expect(STATUS_ORDER).toEqual(["completed", "asked_person", "cut_short", "no_answer", "rejected", "spam", "live"]);
    expect(parseCallsQuery({ status: "transferred" }).status).toBe("transferred");
    expect(parseCallsQuery({ status: "cut_short" }).status).toBe("cut_short");
    expect(parseCallsQuery({ status: "asked_person" }).status).toBe("asked_person");
  });
});

describe("the sentence of a call", () => {
  it("prefers the API's own sentence, then says a refusal, then the summary, the category, the result, the state", () => {
    expect(callSentence(row({ outcome_sentence: "Booked a Saturday visit for 20 sarees." }))).toMatchObject({ kind: "api", text: "Booked a Saturday visit for 20 sarees." });
    expect(callSentence(row({ state: "refused", refuse_reason: "dnd" }))).toEqual({ kind: "refused", reason: "dnd" });
    expect(callSentence(row({ summary_short: "Wants 20 silk sarees." }))).toEqual({ kind: "summary", text: "Wants 20 silk sarees." });
    expect(callSentence(row({ category: "visit_booked" }))).toEqual({ kind: "category", category: "visit_booked" });
    expect(callSentence(row({ category: null }))).toEqual({ kind: "result", result: "positive" });
    expect(callSentence(row({ category: null, outcome: null, state: "no_answer" }))).toEqual({ kind: "state", state: "no_answer" });
  });
  it("says each in words", () => {
    expect(sentenceText(callSentence(row({ state: "refused", refuse_reason: "dnd" })), W, why)).toBe("Not called: why:dnd.");
    expect(sentenceText(callSentence(row({ category: "visit_booked" })), W, why)).toBe("Visit asked for"); // a call never saves a visit (app audit A1)
    expect(sentenceText(callSentence(row({ category: null })), W, why)).toBe("Went well");
    expect(sentenceText(callSentence(row({ category: null, outcome: null, state: "no_answer" })), W, why)).toBe("No answer");
    expect(sentenceText(callSentence(row({ summary_short: "Wants sarees." })), W, why)).toBe("Wants sarees.");
  });
  it("ignores an API sentence that is empty or too long", () => {
    expect(row({ outcome_sentence: "   " }).outcomeSentence).toBeNull();
    expect(row({ outcome_sentence: "x".repeat(161) }).outcomeSentence).toBeNull();
  });
});

describe("what the row also carries now (cost, length, number)", () => {
  it("parses cost, duration and the labelled number; anything odd is null", () => {
    const c = row({ cost_paise: 1250, duration_s: 61, end_reason: "goodbye", line: { id: "l1", label: "Main ••••• 90129" } });
    expect([c.costPaise, c.durationS, c.endReason, c.line]).toEqual([1250, 61, "goodbye", { id: "l1", label: "Main ••••• 90129" }]);
    const d = row({ cost_paise: -1, duration_s: "x", line: { id: "bad id!", label: "x" } });
    expect([d.costPaise, d.durationS, d.line]).toEqual([null, null, null]);
    expect(row({}).costPaise).toBeNull();
  });
});

describe("the address of the page", () => {
  it("reads the query, ignoring anything unknown", () => {
    expect(parseCallsQuery({ status: "spam", when: "7d", line: "l1", q: "  priya   rao " })).toEqual({ bucket: "all", status: "spam", when: "7d", line: "l1", q: "priya rao" });
    expect(parseCallsQuery({ status: "x", when: "year", line: "a b", q: ["one", "two"] })).toEqual({ bucket: "all", status: "all", when: "any", line: null, q: "one" });
    expect(parseCallsQuery({}).q).toBe("");
  });
  it("writes only what differs from the defaults, and can point at one call", () => {
    expect(callsHref("/app/tenants/T", {})).toBe("/app/tenants/T/calls");
    expect(callsHref("/app/tenants/T", { status: "all", when: "any", line: null, q: "" })).toBe("/app/tenants/T/calls");
    expect(callsHref("/app/tenants/T", { status: "live", when: "today", q: "ravi" }, "C1")).toBe("/app/tenants/T/calls/C1?status=live&when=today&q=ravi");
  });
});

describe("date, search and the number dropdown", () => {
  const NOW = Date.parse("2026-11-13T02:00:00Z"); // 07:30 on 13 Nov in India
  it("'today' is the Indian day: a call at 23:00 India time the evening before is not today's", () => {
    expect(new Date(startOfIndiaDay(NOW)).toISOString()).toBe("2026-11-12T18:30:00.000Z");
    expect(inRange("2026-11-12T18:00:00Z", "today", NOW)).toBe(false);
    expect(inRange("2026-11-12T19:00:00Z", "today", NOW)).toBe(true);
    expect(inRange("2026-11-07T10:00:00Z", "7d", NOW)).toBe(true);
    expect(inRange("2026-11-06T10:00:00Z", "7d", NOW)).toBe(false);
    expect(inRange("2026-10-15T10:00:00Z", "30d", NOW)).toBe(true);
    expect(inRange("2026-01-01T10:00:00Z", "any", NOW)).toBe(true);
    expect(inRange("garbage", "today", NOW)).toBe(false);
  });
  it("finds a call by name, by part of a number (spaces and dashes ignored), by the summary and by the sentence", () => {
    const a = row({ who: "Priya Rao", summary_short: "Wants 20 Kanchi sarees" });
    const b = row({ who: "+91 98480 12345", category: "visit_booked" });
    expect(matchesSearch(a, "priya", W, why)).toBe(true);
    expect(matchesSearch(a, "rao priya", W, why)).toBe(true);
    expect(matchesSearch(a, "kanchi", W, why)).toBe(true);
    expect(matchesSearch(a, "ravi", W, why)).toBe(false);
    expect(matchesSearch(b, "98480-123", W, why)).toBe(true);
    expect(matchesSearch(b, "visit asked", W, why)).toBe(true);
    expect(matchesSearch(a, "   ", W, why)).toBe(true);
  });
  it("narrow() keeps date, number and search together; byStatus() then picks the chip", () => {
    const rows = [row({ who: "Ravi", created_at: "2026-11-13T01:00:00Z", line: { id: "l1", label: "Main" } }), row({ who: "Ravi K", created_at: "2026-11-01T01:00:00Z", line: { id: "l2", label: "Shop" } }), row({ who: "Sita", state: "no_answer", created_at: "2026-11-13T01:30:00Z", line: { id: "l1", label: "Main" } })];
    const q = parseCallsQuery({ when: "today", line: "l1", q: "ravi" });
    expect(narrow(rows, q, NOW, W, why).map((c) => c.who)).toEqual(["Ravi"]);
    expect(byStatus(rows, "no_answer").map((c) => c.who)).toEqual(["Sita"]);
    expect(byStatus(rows, "all")).toHaveLength(3);
    expect(lineOptions(rows)).toEqual([{ id: "l1", label: "Main" }, { id: "l2", label: "Shop" }]);
    expect(lineOptions([row({})])).toEqual([]);
  });
});

import { defaultCallId, shortWhen } from "./filter";

describe("the call the panel shows by default, and the short time", () => {
  const NOW = Date.parse("2026-11-13T17:00:00Z"); // 22:30 on 13 Nov, India
  it("the live call first, else the newest; filters are respected; nothing = null", () => {
    const rows = [row({ who: "Newest", state: "completed" }), row({ who: "Live one", live: true, state: "in_progress", outcome: null, category: null }), row({ who: "No answer", state: "no_answer", outcome: null, category: null })];
    const q = (o: Record<string, string> = {}) => parseCallsQuery(o);
    expect(defaultCallId(rows, q(), NOW, W, why)).toBe(rows[1].id);
    expect(defaultCallId(rows, q({ status: "completed" }), NOW, W, why)).toBe(rows[0].id);
    expect(defaultCallId(rows, q({ status: "no_answer" }), NOW, W, why)).toBe(rows[2].id);
    expect(defaultCallId([rows[0], rows[2]], q(), NOW, W, why)).toBe(rows[0].id);
    expect(defaultCallId(rows, q({ status: "spam" }), NOW, W, why)).toBeNull();
    expect(defaultCallId([], q(), NOW, W, why)).toBeNull();
  });
  it("'10:22 pm' for a call made today, '12 Nov' for an earlier day, '' for nonsense (India days)", () => {
    expect(shortWhen("2026-11-13T16:52:00Z", NOW, "en")).toMatch(/^10:22\s?pm$/i);
    expect(shortWhen("2026-11-12T16:52:00Z", NOW, "en")).toBe("12 Nov");
    expect(shortWhen("2026-11-12T19:00:00Z", NOW, "en")).toMatch(/pm|am/i); // 00:30 on the 13th India time is already today
    expect(shortWhen("nope", NOW, "en")).toBe("");
  });
});

describe("a call whose state this screen does not know (a newer API, owner 17 Nov)", () => {
  it("says Needs a look in the sentence, never an empty line", () => {
    const s = callSentence({ state: "unknown", live: false, outcomeSentence: null, summaryShort: null, category: null, outcome: null, refuseReason: null });
    expect(sentenceText(s, { "ph.state.unknown": "Needs a look" }, () => "")).toBe("Needs a look");
  });
});

describe("the API's English sentence in a language with its own script (26 Nov 2026)", () => {
  const api = { state: "completed", live: false, outcomeSentence: "Visit booked", summaryShort: null, category: "visit_booked", outcome: "positive", refuseReason: null } as never;
  it("is replaced by the page's own words when the page has them and the API's sentence is plain English", () => {
    expect(sentenceText(callSentence(api), { "outcome.cat.visit_asked": "విజిట్ కావాలని అడిగారు" }, () => "")).toBe("విజిట్ కావాలని అడిగారు");
  });
  it("stays as the API said it in English (the page's words are English too), or when the API's sentence is not plain English", () => {
    const interested = { ...(api as object), outcomeSentence: "Interested", category: "interested" } as never;
    expect(sentenceText(callSentence(interested), { "outcome.cat.interested": "Interested!" }, () => "")).toBe("Interested");
    const own = { ...(interested as object), outcomeSentence: "ఆసక్తి ఉంది" } as never;
    expect(sentenceText(callSentence(own), { "outcome.cat.interested": "ఇంట్రెస్ట్ ఉంది" }, () => "")).toBe("ఆసక్తి ఉంది");
    // with C1's outcome code (always sent since 26 Nov) a call's "Visit booked" is the page's "Visit asked for", in English too (a call never saves a visit: app audit A1)
    expect(sentenceText(callSentence({ ...(api as object), outcomeCode: "category_visit_booked" } as never), { "outcome.cat.visit_asked": "Visit asked for" }, () => "")).toBe("Visit asked for");
  });
});

describe("the API's outcome_code is worded in the person's language (26 Nov 2026)", () => {
  const row = (over: Record<string, unknown>) => ({ state: "completed", live: false, outcomeSentence: "Visit booked", outcomeCode: "category_visit_booked", summaryShort: null, category: "visit_booked", outcome: "positive", refuseReason: null, ...over }) as never;
  it("uses the page's words for the code first, the English sentence only when the page has none", () => {
    expect(sentenceText(callSentence(row({})), { "outcome.cat.visit_asked": "విజిట్ కావాలని అడిగారు" }, () => "")).toBe("విజిట్ కావాలని అడిగారు");
    expect(sentenceText(callSentence(row({ outcomeCode: "refused_a_new_reason", outcomeSentence: "Not called: a new reason" })), { "oc.refused": "కాల్ చేయలేదు" }, () => "")).toBe("Not called: a new reason");
    expect(sentenceText(callSentence(row({ outcomeCode: null })), {}, () => "")).toBe("Visit booked");
    // C1's #1534: the staff pause's words name the product as {brand}; the screen fills it in
    expect(sentenceText(callSentence(row({ outcomeCode: "refused_outbound_paused_by_staff", outcomeSentence: "Not called: Stack19 has paused outgoing calls for now" })), { "oc.refused_outbound_paused_by_staff": "కాల్ చేయలేదు: {brand} ప్రస్తుతానికి అవుట్‌గోయింగ్ కాల్స్‌ని ఆపింది" }, () => "")).toBe("కాల్ చేయలేదు: Stack19 ప్రస్తుతానికి అవుట్‌గోయింగ్ కాల్స్‌ని ఆపింది");
  });
  it("every code the API can send has words in all four languages (the list is C1's call_words.all_codes)", async () => {
    const { appDict } = await import("@/i18n/app");
    const codes = ["live", "refused", "handover", "asked_person", "asked_person_done", "quick_hangup", "cut_short", "finished", ...["blocked_caller", "outside_window", "outside_hours", "holiday", "no_consent", "no_proof_of_request", "prospect_no_ai_call", "suppressed", "dnd", "dnd_unknown", "workspace_paused", "complaints_pause", "billing_blocked", "enquiry_too_old", "outbound_not_real", "no_own_number", "usage_not_accepted", "outbound_paused_by_staff", "daily_cap"].map((r) => `refused_${r}`), ...["no_answer", "busy", "voicemail", "failed", "cancelled", "queued", "ringing"].map((x) => `state_${x}`), ...["interested", "visit_booked", "order_likely", "not_interested", "wrong_number", "too_costly", "call_back_later", "already_bought", "do_not_call"].map((x) => `category_${x}`), ...["positive", "negative", "unclear", "no_answer", "failed"].map((x) => `outcome_${x}`)];
    for (const l of ["en", "te", "hi", "kn"] as const) {
      const d = appDict(l) as Record<string, string>;
      for (const c of codes) expect(d[`oc.${c}`], `${l} ${c}`).toBeTruthy();
    }
    expect((appDict("te") as Record<string, string>)["oc.category_visit_booked"]).toBe("విజిట్ బుక్ అయింది");
  });
});
