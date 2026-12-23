import { afterEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { KNOWS_KEYS, parseKnows, readKnows, type KnowsKey } from "./assistant-knows";
import { ApiAuthError, ApiRequestError } from "./client";

const T = "22222222-2222-4222-8222-222222222222";
const wire = (data: Partial<Record<KnowsKey, unknown>> = {}, over: object = {}) => ({ available: true, reason: null, items: KNOWS_KEYS.map((key) => ({ key, known: true, summary: "text", data: data[key] ?? null })), notes_fit: true, ...over });
const fact = (key: KnowsKey, data: unknown) => {
  const k = parseKnows(wire({ [key]: data }));
  if (!k?.available) throw new Error("the item was hidden");
  return k.items.find((i) => i.key === key)?.fact;
};
const h = { open: "09:00", close: "19:00" };
const monToSat = { mon: h, tue: h, wed: h, thu: h, fri: h, sat: h, sun: null };
afterEach(() => request.mockReset());

describe("parseKnows", () => {
  it("reads all seven items, in order", () => {
    const k = parseKnows(wire());
    expect(k?.available && k.items.map((i) => i.key)).toEqual([...KNOWS_KEYS]);
    expect(k).toMatchObject({ available: true, notesFit: true });
  });
  it("available=false is its own answer", () => {
    for (const reason of ["refused", "unavailable"]) expect(parseKnows({ available: false, reason, items: [], notes_fit: true })).toEqual({ available: false });
  });
  it("setup_draft (C1 #1709): true is kept, also with available=false; false, another type or missing (an older API) leaves it out", () => {
    expect(parseKnows(wire({}, { setup_draft: true }))).toMatchObject({ available: true, setupDraft: true });
    expect(parseKnows({ available: false, reason: "refused", items: [], notes_fit: true, setup_draft: true })).toEqual({ available: false, setupDraft: true });
    for (const v of [false, "true", 1]) expect(parseKnows(wire({}, { setup_draft: v }))).not.toHaveProperty("setupDraft");
    expect(parseKnows(wire())).not.toHaveProperty("setupDraft");
  });
  it("name_town with a name and no town (C1 #1709: known=false, data {name, town: null}) keeps the name as its fact; no name = no fact", () => {
    const one = (data: unknown) => {
      const json = wire({ name_town: data });
      json.items[0] = { ...json.items[0], known: false };
      const k = parseKnows(json);
      return k?.available ? k.items[0] : null;
    };
    expect(one({ name: "Sri Silks", town: null })).toEqual({ key: "name_town", known: false, summary: "text", fact: { kind: "name", name: "Sri Silks", town: null } });
    expect(one(null)?.fact).toBeNull();
  });
  it("an unknown shape is null", () => {
    const good = wire();
    const items = (change: object) => ({ ...good, items: good.items.map((x, i) => (i === 2 ? { ...x, ...change } : x)) });
    for (const bad of [null, [], "x", {}, { items: good.items }, { ...good, available: "yes" }, { ...good, items: good.items.slice(1) }, { ...good, items: [...good.items].reverse() }, { ...good, notes_fit: undefined }, items({ key: "other" }), items({ known: "true" }), items({ known: undefined }), items({ summary: 5 })]) expect(parseKnows(bad)).toBeNull();
  });
  it("both forms of the hours give the same week", () => {
    expect(fact("hours", monToSat)).toEqual({ kind: "hours", week: monToSat });
    expect(fact("hours", { days: [1, 2, 3, 4, 5, 6], from: "09:00", to: "19:00" })).toEqual({ kind: "hours", week: monToSat });
  });
  it("reads the other facts", () => {
    expect(fact("name_town", { name: "Sri Silks", town: null })).toEqual({ kind: "name", name: "Sri Silks", town: null });
    expect(fact("address_map", { address_set: true, map_set: false })).toEqual({ kind: "address", mapSet: false });
    expect(fact("prices", { from_rupees: 500, up_to_rupees: 100000 })).toEqual({ kind: "prices", fromPaise: 50_000, upToPaise: 10_000_000 });
    expect(fact("prices", { count: 4 })).toEqual({ kind: "count", count: 4 });
    expect(fact("call_back", { name: "Lakshmi" })).toEqual({ kind: "person", name: "Lakshmi" });
  });
  it("who calls back: C1's `choice` (team | owner | name, `saved` either way), today's `name` alone, and its detail even when known=false", () => {
    expect(fact("call_back", { name: "team", choice: "team", saved: false })).toEqual({ kind: "person", name: "team", who: "team", saved: false });
    expect(fact("call_back", { name: "owner", choice: "owner", saved: true })).toEqual({ kind: "person", name: "owner", who: "owner", saved: true });
    expect(fact("call_back", { name: "Ravi", choice: "name", saved: true })).toEqual({ kind: "person", name: "Ravi", who: "name", saved: true });
    expect(fact("call_back", { name: " ", choice: "name", saved: true })).toBeNull();
    expect(fact("call_back", { name: "owner" })).toEqual({ kind: "person", name: "owner" });
    const w = wire({ call_back: { name: "owner", choice: "owner", saved: false }, hours: monToSat });
    const k = parseKnows({ ...w, items: w.items.map((x) => (x.key === "call_back" || x.key === "hours" ? { ...x, known: false } : x)) });
    expect(k?.available && k.items.find((i) => i.key === "call_back")).toEqual({ key: "call_back", known: false, summary: "text", fact: { kind: "person", name: "owner", who: "owner", saved: false } });
    expect(k?.available && k.items.find((i) => i.key === "hours")?.fact).toBeNull(); // only who calls back keeps its detail
  });
  it("null or bad data loses only the detail: the item stays known", () => {
    const sixDays = { mon: h, tue: h, wed: h, thu: h, fri: h, sat: h };
    const bad: [KnowsKey, unknown][] = [["name_town", { name: 3 }], ["address_map", { map_set: true }], ["hours", sixDays], ["hours", { ...monToSat, mon: { open: "9am", close: "19:00" } }], ["hours", { days: [0, 8], from: "09:00", to: "19:00" }], ["sells", { count: -1 }], ["sells", "18"], ["prices", { from_rupees: 900, up_to_rupees: 5 }], ["never_promise", []], ["call_back", { name: " " }]];
    for (const [key, data] of [...bad, ...KNOWS_KEYS.map((k): [KnowsKey, unknown] => [k, null])]) {
      const k = parseKnows(wire({ [key]: data }));
      expect(k?.available && k.items.find((i) => i.key === key), `${key} ${JSON.stringify(data)}`).toEqual({ key, known: true, summary: "text", fact: null });
    }
  });
});

describe("readKnows", () => {
  it("asks the one address", async () => {
    request.mockResolvedValue(wire());
    expect(await readKnows("tok", T)).toMatchObject({ available: true });
    expect(request).toHaveBeenCalledWith(`/v1/tenants/${T}/ai-assistant/knows`, "tok");
  });
  it("404, 403, a failure and an odd answer are null, with no error; an expired sign-in is passed on", async () => {
    for (const e of [new ApiRequestError(404, "not_found", "x"), new ApiRequestError(403, "forbidden", "x"), new Error("down")]) {
      request.mockRejectedValueOnce(e);
      expect(await readKnows("tok", T)).toBeNull();
    }
    request.mockResolvedValueOnce({ hello: 1 });
    expect(await readKnows("tok", T)).toBeNull();
    request.mockRejectedValueOnce(new ApiAuthError("x"));
    await expect(readKnows("tok", T)).rejects.toBeInstanceOf(ApiAuthError);
  });
});
