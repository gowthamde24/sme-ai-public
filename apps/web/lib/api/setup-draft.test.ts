import { afterEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiContractError, ApiRequestError } from "./client";
import { confirmSetup, draftRefusalOf, draftSetup, exactValue, parseSetupDraft, parseSetupSaved, refusalOf, type SetupField } from "./setup-draft";

const T = "22222222-2222-4222-8222-222222222222";
const h = { open: "09:00", close: "19:00" };
const week = { mon: h, tue: h, wed: h, thu: h, fri: h, sat: h, sun: null };
const GOOD: [SetupField, unknown][] = [
  ["name", "Sri Silks"], ["town", "Dharmavaram"], ["address_line", "12, Main Road"], ["hours", week], ["items", [{ name: "Saree" }]], ["price_ranges", [{ name: "Saree", from_paise: 50_000, up_to_paise: 100_000 }]],
  ["prices", [{ name: "Blouse", paise: 45_050 }]], ["never_promise", ["same-day delivery"]], ["call_back_person", "Lakshmi"],
];
const wire = (answers: unknown, over: object = {}) => ({ draft_id: "d.1", answers, missing: [], ...over });
const one = (field: string, value: unknown) => parseSetupDraft(wire([{ field, value, words: "w" }]))?.answers[0]?.value;
afterEach(() => request.mockReset());

describe("parseSetupDraft: C1 #1709's items_total and owner_only", () => {
  const items = [{ field: "items", value: [{ name: "Saree" }], words: null }];
  it("items_total only with items_cut, a whole number over 50; anything else is left out", () => {
    expect(parseSetupDraft(wire(items, { items_cut: true, items_total: 73 }))).toMatchObject({ itemsCut: true, itemsTotal: 73 });
    for (const bad of [50, 7.5, "73", null]) expect(parseSetupDraft(wire(items, { items_cut: true, items_total: bad }))).not.toHaveProperty("itemsTotal");
    expect(parseSetupDraft(wire(items, { items_total: 73 }))).not.toHaveProperty("itemsTotal");
  });
  it("owner_only: the known fields, once each; [] for the Owner; missing (an older API) = left out", () => {
    expect(parseSetupDraft(wire([], { owner_only: ["prices", "prices", "shoe_size", 4, "name"] }))?.ownerOnly).toEqual(["prices", "name"]);
    expect(parseSetupDraft(wire([], { owner_only: [] }))?.ownerOnly).toEqual([]);
    expect(parseSetupDraft(wire([]))).not.toHaveProperty("ownerOnly");
    expect(parseSetupDraft(wire([], { owner_only: "prices" }))).not.toHaveProperty("ownerOnly");
  });
});

describe("parseSetupDraft", () => {
  it("reads every field with the owner's words, and the missing ones", () => {
    const d = parseSetupDraft(wire(GOOD.map(([field, value]) => ({ field, value, words: ` said ${field} ` }))));
    expect(d).toEqual({ draftId: "d.1", answers: GOOD.map(([field, value]) => ({ field, value, words: `said ${field}` })), missing: [] });
    expect(parseSetupDraft(wire([], { missing: ["town", "town", "shoe_size", 4] }))?.missing).toEqual(["town"]);
  });
  it("is null without a draft id", () => {
    for (const bad of [null, [], "x", {}, { answers: [] }, wire([], { draft_id: "" }), wire([], { draft_id: 4 })]) expect(parseSetupDraft(bad)).toBeNull();
  });
  it("drops an odd answer and keeps the rest; ignores what it does not know", () => {
    const d = parseSetupDraft(wire([{ field: "name", value: 7, words: "x" }, null, "x", { field: "horoscope", value: "leo" }, { field: "town", value: " Hindupur ", words: 5, sure: true }, { field: "town", value: "Second" }], { extra: 1 }));
    expect(d?.answers).toEqual([{ field: "town", value: "Hindupur", words: null }]);
    expect(parseSetupDraft({ draft_id: "d", answers: "none", missing: "none" })).toEqual({ draftId: "d", answers: [], missing: [] });
  });
  it("a day that is not named is never taken as closed: the hours are not used", () => {
    const { sun: _sun, ...six } = week;
    expect(_sun).toBeNull();
    for (const bad of [six, { ...week, mon: { open: "9am", close: "19:00" } }, { ...week, mon: { open: "19:00", close: "09:00" } }, { mon: null, tue: null, wed: null, thu: null, fri: null, sat: null, sun: null }, null]) expect(one("hours", bad)).toBeUndefined();
    expect(one("hours", { ...week, mon: { open: "09:00", close: "24:00" } })).toMatchObject({ mon: { close: "24:00" }, sun: null });
  });
  it("keeps the good rows of a list, at most 50 (20 for what is never promised)", () => {
    expect(one("items", [{ name: "A", colour: "red" }, { name: "" }, {}, null, { name: "B" }])).toEqual([{ name: "A" }, { name: "B" }]);
    expect(one("items", Array.from({ length: 60 }, (_, i) => ({ name: `n${i}` })))).toHaveLength(50);
    expect(one("never_promise", Array.from({ length: 30 }, (_, i) => `no ${i}`))).toHaveLength(20);
    expect(one("prices", [{ name: "A", paise: 1.5 }, { name: "B", paise: 0 }, { name: "C", paise: "9" }, { name: "D", paise: 900 }])).toEqual([{ name: "D", paise: 900 }]);
    expect(one("price_ranges", [{ name: "A", from_paise: 900, up_to_paise: 100 }])).toBeUndefined();
  });
});

it("exactValue refuses a list that would lose a row", () => {
  expect(exactValue("items", [{ name: "A" }, { name: "" }])).toBeNull();
  expect(exactValue("items", [{ name: "A" }])).toEqual([{ name: "A" }]);
  expect(exactValue("name", "  ")).toBeNull();
});

it("saved only for `saved: true` of the same field", () => {
  expect(parseSetupSaved({ field: "town", saved: true, where: "profile" }, "town")).toEqual({ where: "profile" });
  expect(parseSetupSaved({ field: "town", saved: true, where: "moon" }, "town")).toEqual({ where: null });
  for (const bad of [null, {}, { field: "town" }, { field: "town", saved: "true" }, { field: "name", saved: true }]) expect(parseSetupSaved(bad, "town")).toBeNull();
});

it("items_skipped (C1 #1710): kept on a list's answer when a whole number above 0; missing, 0, odd or on another field = left out; left_empty needs nothing", () => {
  for (const f of ["items", "prices", "price_ranges"] as const) expect(parseSetupSaved({ field: f, saved: true, where: "sell_list", items_skipped: 3 }, f)).toEqual({ where: "sell_list", skipped: 3 });
  for (const n of [0, -1, 2.5, "3", null]) expect(parseSetupSaved({ field: "items", saved: true, where: "sell_list", items_skipped: n }, "items")).toEqual({ where: "sell_list" });
  expect(parseSetupSaved({ field: "items", saved: true, where: "sell_list" }, "items")).toEqual({ where: "sell_list" });
  expect(parseSetupSaved({ field: "town", saved: true, where: "profile", items_skipped: 3 }, "town")).toEqual({ where: "profile" });
  expect(parseSetupSaved({ field: "call_back_person", saved: true, where: "talk_training", left_empty: true }, "call_back_person")).toEqual({ where: "talk_training" });
});

it("a refusal is a closed word; an unknown code is told by its status or is the general one", () => {
  const of = (status: number, code: string) => refusalOf(new ApiRequestError(status, code, "English text"));
  expect([of(410, "draft_expired"), of(403, "forbidden_field"), of(422, "nothing_found"), of(422, "file_too_large"), of(403, "mfa_required")]).toEqual(["draft_expired", "forbidden_field", "nothing_found", "file_too_large", "mfa_required"]);
  expect([of(422, "sheet_refused"), of(503, "model_busy"), of(422, "validation_error"), of(422, "text_not_clean"), of(403, "x"), of(429, "x"), of(409, "constructor"), refusalOf(new Error("x"))]).toEqual(["file_unreadable", "model_unavailable", "invalid", "invalid", "failed", "rate_limited", "failed", "failed"]);
  expect([of(403, "waiting_for_whatsapp"), of(403, "workspace_read_only"), of(403, "forbidden"), of(429, "run_limit_reached")]).toEqual(["waiting_for_whatsapp", "workspace_read_only", "forbidden", "run_limit_reached"]);
  expect([refusalOf(new ApiRequestError(422, "talk_training_invalid", "x", "too_many_never_say")), refusalOf(new ApiRequestError(422, "talk_training_invalid", "x", "invalid"))]).toEqual(["too_many", "invalid"]);
});

describe("the two calls", () => {
  it("send the contract's bodies", async () => {
    request.mockResolvedValue(wire([]));
    await draftSetup("tok", T, { kind: "text", text: "hello", language: "te" });
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/ai-assistant/setup/draft`, "tok", { method: "POST", body: JSON.stringify({ kind: "text", text: "hello", language: "te" }) });
    await draftSetup("tok", T, { kind: "file", filename: "file.pdf", contentBase64: "QQ==", language: "kn" });
    expect(JSON.parse(request.mock.lastCall?.[2].body)).toEqual({ kind: "file", filename: "file.pdf", content_base64: "QQ==", language: "kn" });
    request.mockResolvedValue({ field: "town", saved: true, where: "profile" });
    await confirmSetup("tok", T, { draftId: "d.1", field: "town", value: "Hindupur" });
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/ai-assistant/setup/confirm`, "tok", { method: "POST", body: JSON.stringify({ draft_id: "d.1", field: "town", value: "Hindupur" }) });
  });
  it("an answer that is not the contract's is an error, not a save", async () => {
    request.mockResolvedValue({ ok: true });
    await expect(confirmSetup("tok", T, { draftId: "d", field: "town", value: "x" })).rejects.toBeInstanceOf(ApiContractError);
    await expect(draftSetup("tok", T, { kind: "text", text: "x", language: "en" })).rejects.toBeInstanceOf(ApiContractError);
    await expect(draftSetup("tok", "../x", { kind: "text", text: "x", language: "en" })).rejects.toBeInstanceOf(ApiContractError);
  });
});

describe("one-go wiring (23 Dec)", () => {
  it("items_cut: true is kept only with the items it speaks of; absent, false or odd is nothing", () => {
    const items = [{ field: "items", value: [{ name: "Saree" }], words: "w" }];
    expect(parseSetupDraft(wire(items, { items_cut: true }))?.itemsCut).toBe(true);
    expect(parseSetupDraft(wire(items))).not.toHaveProperty("itemsCut");
    expect(parseSetupDraft(wire(items, { items_cut: false }))).not.toHaveProperty("itemsCut");
    expect(parseSetupDraft(wire(items, { items_cut: "yes" }))).not.toHaveProperty("itemsCut");
    expect(parseSetupDraft(wire([{ field: "town", value: "Guntur", words: "w" }], { items_cut: true }))).not.toHaveProperty("itemsCut");
  });
  it("a draft's 404 is an older API (unavailable); every other refusal is read as before", () => {
    expect(draftRefusalOf(new ApiRequestError(404, "not_found", "x"))).toBe("unavailable");
    expect(draftRefusalOf(new ApiRequestError(404, "http_error", "x"))).toBe("unavailable");
    expect(draftRefusalOf(new ApiRequestError(429, "rate_limited", "x"))).toBe("rate_limited");
    expect(draftRefusalOf(new Error("x"))).toBe("failed");
    expect(refusalOf(new ApiRequestError(404, "not_found", "x"))).toBe("failed"); // (a confirm's 404 is its caller's: draft_expired)
  });
});
