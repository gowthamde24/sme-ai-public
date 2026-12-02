import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { parseAssistantStyle } from "@/lib/api/assistant-style";

import { readTalkPrefs, saveTalkPrefs } from "./source";

const T = "11111111-1111-4111-8111-111111111111";
const SEVEN = ["friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"];
const styleBody = (value = "calm_caring", saved = true) => ({ value, saved, options: SEVEN.map((id) => ({ id, label: { en: id }, hint: { en: id }, best_for: [], reviewed: true })) });
const prefsBody = (style = "respectful") => ({ language: "en", voice: null, style, address: "by_name", words: "mix", speed: "normal", is_default: true, options: { voices: [], style: ["friendly", "respectful", "very_formal", "short_direct"], address: ["by_name", "sir_madam"], words: ["pure", "mix", "more_english"], speed: ["slower", "normal", "faster"] } });

let calls: { path: string; method: string }[] = [];
const serve = (routes: Record<string, { status: number; body: unknown }>) =>
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const u = new URL(String(url));
      const key = `${init?.method ?? "GET"} ${u.pathname}`;
      calls.push({ path: u.pathname, method: init?.method ?? "GET" });
      const r = routes[key] ?? { status: 404, body: { error: { code: "not_found", message: "x" } } };
      return new Response(JSON.stringify(r.body), { status: r.status, headers: { "content-type": "application/json" } });
    }),
  );
beforeEach(() => {
  calls = [];
  vi.stubEnv("OWNER_TALK_PREFS", "1");
  vi.stubEnv("ASSISTANT_STYLE_SCREENS", "1");
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("the owner's own assistant style (C1's me/assistant-style)", () => {
  it("reads the value and the seven ids; a value that is not one of them, or no options, is nothing", () => {
    expect(parseAssistantStyle(styleBody())).toEqual({ value: "calm_caring", saved: true, options: SEVEN });
    expect(parseAssistantStyle({ ...styleBody(), value: "casual" })).toBeNull();
    expect(parseAssistantStyle({ value: "friendly", saved: false, options: [] })).toBeNull();
    expect(parseAssistantStyle({ ...styleBody("friendly"), options: [{ id: "casual" }, { id: "friendly" }] })?.options).toEqual(["friendly"]);
  });
  it("on: the style and the seven ids come from the route; the rest is owner-talk-prefs", async () => {
    serve({ "GET /v1/me/talk-prefs": { status: 200, body: prefsBody() }, [`GET /v1/tenants/${T}/me/assistant-style`]: { status: 200, body: styleBody() } });
    const out = await readTalkPrefs("tok", "en", T);
    expect(out).toMatchObject({ mode: "ok", mock: false, data: { style: "calm_caring", address: "by_name", options: { style: SEVEN } } });
  });
  it("the route missing (404) is the fallback: exactly what owner-talk-prefs says", async () => {
    serve({ "GET /v1/me/talk-prefs": { status: 200, body: prefsBody("very_formal") } });
    const out = await readTalkPrefs("tok", "en", T);
    expect(out).toMatchObject({ mode: "ok", data: { style: "very_formal", options: { style: ["friendly", "respectful", "very_formal", "short_direct"] } } });
  });
  it("off: the route is never asked", async () => {
    vi.stubEnv("ASSISTANT_STYLE_SCREENS", "");
    serve({ "GET /v1/me/talk-prefs": { status: 200, body: prefsBody() } });
    await readTalkPrefs("tok", "en", T);
    expect(calls.some((c) => c.path.includes("assistant-style"))).toBe(false);
  });
  it("saving a style goes to the route (own value, null never sent for a choice) and the answer carries the new style", async () => {
    serve({ [`PUT /v1/tenants/${T}/me/assistant-style`]: { status: 200, body: styleBody("cheerful") }, "GET /v1/me/talk-prefs": { status: 200, body: prefsBody() } });
    const out = await saveTalkPrefs("tok", "en", { style: "cheerful" }, T);
    expect(out).toMatchObject({ ok: true, data: { style: "cheerful", changed: ["style"] } });
    expect(calls.find((c) => c.method === "PUT")?.path).toBe(`/v1/tenants/${T}/me/assistant-style`);
    expect(calls.some((c) => c.method === "PUT" && c.path === "/v1/me/talk-prefs")).toBe(false);
  });
  it("saving a style while the route is missing falls back to owner-talk-prefs; another field never touches the route", async () => {
    serve({ "PUT /v1/me/talk-prefs": { status: 200, body: prefsBody("friendly") } });
    expect(await saveTalkPrefs("tok", "en", { style: "friendly" }, T)).toMatchObject({ ok: true, data: { style: "friendly" } });
    calls = [];
    serve({ "PUT /v1/me/talk-prefs": { status: 200, body: prefsBody() } });
    await saveTalkPrefs("tok", "en", { speed: "faster" }, T);
    expect(calls.some((c) => c.path.includes("assistant-style") && c.method === "PUT")).toBe(false);
  });
  it("a style the route refuses (422) is invalid, and is NOT retried the old way", async () => {
    serve({ [`PUT /v1/tenants/${T}/me/assistant-style`]: { status: 422, body: { error: { code: "validation_error", message: "x" } } }, "PUT /v1/me/talk-prefs": { status: 200, body: prefsBody() } });
    expect(await saveTalkPrefs("tok", "en", { style: "quick" }, T)).toEqual({ ok: false, error: "invalid" });
    expect(calls.some((c) => c.path === "/v1/me/talk-prefs")).toBe(false);
  });
});
