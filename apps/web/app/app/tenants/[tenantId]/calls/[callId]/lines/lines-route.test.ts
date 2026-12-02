import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ user: vi.fn(), lines: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => h.user() }));
vi.mock("@/lib/api/call-lines", () => ({ getCallLines: (...a: unknown[]) => h.lines(...a) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { GET } from "./route";

const T = "66666666-6666-4666-8666-666666666666";
const C = "33333333-3333-4333-8333-333333333333";
const call = (after = "0", t = T, c = C) => GET(new NextRequest(`https://app.test/app/tenants/${t}/calls/${c}/lines?after=${after}`), { params: Promise.resolve({ tenantId: t, callId: c }) });
const answer = { live: true, state: "in_progress", ended: false, canWhisper: true, source: "memory", lines: [{ i: 0, line: { who: "assistant" as const, text: "Namaste", textEn: "Hello" } }], next: 1 };

beforeEach(() => {
  vi.stubEnv("DESIGN_V6", "1");
  h.user.mockReset().mockResolvedValue({ accessToken: "tok" });
  h.lines.mockReset().mockResolvedValue(answer);
});

describe("GET .../calls/{id}/lines (the live panel's cheap read)", () => {
  it("makes ONE API read and answers in the API's own field names, never cached", async () => {
    const r = await call("3");
    expect(r.status).toBe(200);
    expect(r.headers.get("cache-control")).toBe("no-store");
    expect(await r.json()).toEqual({ live: true, state: "in_progress", ended: false, can_whisper: true, source: "memory", lines: [{ i: 0, who: "assistant", text: "Namaste", text_en: "Hello" }], next: 1 });
    expect(h.lines).toHaveBeenCalledTimes(1);
    expect(h.lines).toHaveBeenCalledWith("tok", T, C, 3);
  });
  it("`after` is a whole number from 0 to 2000 (none = 0); anything else is a 400 and nothing is asked", async () => {
    for (const bad of ["-1", "1.5", "abc", "2001"]) expect((await call(bad)).status).toBe(400);
    expect((await call("")).status).toBe(200);
    expect(h.lines).toHaveBeenCalledTimes(1);
    expect(h.lines).toHaveBeenCalledWith("tok", T, C, 0);
  });
  it("a bad id or the screens off is a plain 404; nobody signed in is a 401; nothing is asked", async () => {
    expect((await call("0", "x", C)).status).toBe(404);
    expect((await call("0", T, "../x")).status).toBe(404);
    vi.stubEnv("DESIGN_V6", "");
    expect((await call()).status).toBe(404);
    vi.stubEnv("DESIGN_V6", "1");
    h.user.mockRejectedValueOnce(new Error("no session"));
    expect((await call()).status).toBe(401);
    expect(h.lines).not.toHaveBeenCalled();
  });
  it("the API's refusals pass as plain statuses (Sales 403, another workspace's call 404, a missing route 404, sign-in over 401); anything else is a 502 with no body", async () => {
    h.lines.mockRejectedValueOnce(new ApiRequestError(403, "forbidden", "x"));
    expect((await call()).status).toBe(403);
    h.lines.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect((await call()).status).toBe(404);
    h.lines.mockRejectedValueOnce(new ApiRequestError(405, "x", "x"));
    expect((await call()).status).toBe(404);
    h.lines.mockRejectedValueOnce(new ApiAuthError("x"));
    expect((await call()).status).toBe(401);
    h.lines.mockRejectedValueOnce(new Error("boom"));
    const r = await call();
    expect(r.status).toBe(502);
    expect(await r.text()).toBe("");
  });
});
