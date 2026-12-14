import { describe, expect, it } from "vitest";

import { AGENT_KEYS, parseAgentsStatus, whyOffOf } from "./today";

const row = (agent: string, extra: Record<string, unknown> = {}) => ({ agent, state: "switched_off", job: "Waiting", last_event: null, ...extra });

describe("why_off on the helpers' status (C1's agents-switches.md, 14 Dec 2026)", () => {
  it("reads the four closed words; anything else or absent is null", () => {
    expect(whyOffOf("not_open_for_workspace")).toBe("not_open_for_workspace");
    expect(whyOffOf("platform_off")).toBe("platform_off");
    expect(whyOffOf("something_new")).toBeNull();
    expect(whyOffOf(undefined)).toBeNull();
    const parsed = parseAgentsStatus(AGENT_KEYS.map((a, i) => row(a, i === 0 ? { why_off: "not_open_for_workspace" } : {})));
    expect(parsed[0].why_off).toBe("not_open_for_workspace");
    expect(parsed[1].why_off).toBeNull();
  });
});
