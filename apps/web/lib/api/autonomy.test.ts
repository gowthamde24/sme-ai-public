import { afterEach, describe, expect, it, vi } from "vitest";

import { getAutonomy, parseAutonomy, putAutonomy } from "./autonomy";

const T = "11111111-1111-4111-8111-111111111111";
afterEach(() => vi.unstubAllGlobals());
const stub = (body: unknown) => {
  const f = vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } }));
  vi.stubGlobal("fetch", f);
  return f;
};

describe("What it may do on its own (C1's assistant-autonomy.md)", () => {
  it("reads the level, both raw values and whether the assistant's settings were ever saved; custom is a level of its own", () => {
    expect(parseAutonomy({ level: "routine", auto_reply: true, book_visits: false, saved: true })).toEqual({ level: "routine", autoReply: true, bookVisits: false, saved: true });
    expect(parseAutonomy({ level: "custom", auto_reply: false, book_visits: true, saved: true }).level).toBe("custom");
    expect(parseAutonomy({ level: "ask_all", auto_reply: false, book_visits: false }).saved).toBe(false);
  });
  it("an answer that is not the contract is refused, never half read", () => {
    for (const bad of [null, [], {}, { level: "everything", auto_reply: true, book_visits: true }, { level: "routine", auto_reply: "yes", book_visits: false }, { level: "routine", auto_reply: true }]) expect(() => parseAutonomy(bad)).toThrow();
  });
  it("GET asks the workspace's own route; PUT sends the level and nothing else", async () => {
    const f = stub({ level: "routine_and_visits", auto_reply: true, book_visits: true, saved: true });
    expect((await getAutonomy("tok", T)).level).toBe("routine_and_visits");
    expect(String((f.mock.calls[0] as unknown[])[0])).toContain(`/v1/tenants/${T}/assistant/autonomy`);
    await putAutonomy("tok", T, "ask_all");
    const init = (f.mock.calls[1] as unknown[])[1] as { method: string; body: string };
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toEqual({ level: "ask_all" });
  });
});
