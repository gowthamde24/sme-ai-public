import { afterEach, describe, expect, it, vi } from "vitest";

import { getTextRetention, parseTextRetention, putTextRetention } from "./text-retention";

const T = "11111111-1111-4111-8111-111111111111";
afterEach(() => vi.unstubAllGlobals());
const stub = (body: unknown) => {
  const f = vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } }));
  vi.stubGlobal("fetch", f);
  return f;
};

describe("How long call text is kept (C1's calls-search.md)", () => {
  it("reads days (null = never, or 30, 90, 180, 365) and the options; missing options are the four documented", () => {
    expect(parseTextRetention({ days: null, options: [30, 90, 180, 365], updated_at: null })).toEqual({ days: null, options: [30, 90, 180, 365] });
    expect(parseTextRetention({ days: 90 })).toEqual({ days: 90, options: [30, 90, 180, 365] });
    expect(parseTextRetention({ days: 30, options: [30, 7, "x", 365] }).options).toEqual([30, 365]);
  });
  it("an answer that is not the contract is refused, never half read", () => {
    for (const bad of [null, [], {}, { days: 7 }, { days: "30" }, { days: 0 }]) expect(() => parseTextRetention(bad)).toThrow();
  });
  it("GET asks the workspace's own route; PUT sends days and nothing else (null for never)", async () => {
    const f = stub({ days: 180, options: [30, 90, 180, 365] });
    expect((await getTextRetention("tok", T)).days).toBe(180);
    expect(String((f.mock.calls[0] as unknown[])[0])).toContain(`/v1/tenants/${T}/calls/text-retention`);
    await putTextRetention("tok", T, null);
    const init = (f.mock.calls[1] as unknown[])[1] as { method: string; body: string };
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toEqual({ days: null });
  });
  it("a bad workspace id never reaches the network", async () => {
    const f = stub({ days: null });
    await expect(getTextRetention("tok", "nope")).rejects.toThrow();
    expect(f).not.toHaveBeenCalled();
  });
});
