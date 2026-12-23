import { readFileSync } from "node:fs";
import { join } from "node:path";

import { afterEach, describe, expect, it, vi } from "vitest";

import { parseJobsToday } from "@/lib/api/jobs-parse";
import { TARGET_TYPES } from "@/lib/api/today";
import { NEEDS_TARGETS } from "./types";

const API = join(__dirname, "../../../../services/ai-api/app");
const words = (s: string) => [...s.matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
/** Today's own target types: `class Target` of app/today/models.py. */
const todayTypes = words(/class Target\(_Out\):[\s\S]*?type: Literal\[([^\]]*)\]/.exec(readFileSync(join(API, "today/models.py"), "utf8"))?.[1] ?? "");
/** `TARGET_TYPE` of app/jobs/needs.py: which of them are sent under another word (the rest pass unchanged). */
const map = Object.fromEntries([...(/TARGET_TYPE: dict\[str, str\] = \{([^}]*)\}/.exec(readFileSync(join(API, "jobs/needs.py"), "utf8"))?.[1] ?? "").matchAll(/"([a-z_]+)": "([a-z_]+)"/g)].map((m) => [m[1], m[2]]));
const sent = [...new Set(todayTypes.map((t) => map[t] ?? t))];
const item = (type: string) => ({ id: `i-${type}`, code: "a_code", kind: "a_kind", at: "2026-12-23T03:10:00Z", customer: "", summary: "", target: { type, id: "t-1" } });

afterEach(() => vi.restoreAllMocks());

describe("what waits for the owner: every target the API can send (needs.py, today/models.py)", () => {
  it("finds the API's lists", () => {
    expect(todayTypes.length).toBeGreaterThan(15);
    expect(Object.keys(map).length).toBeGreaterThan(8);
    expect(sent).toEqual(expect.arrayContaining(["price_list", "billing", "lead_sources", "connectors", "approval"]));
  });
  it.each(sent)("knows %s", (type) => {
    expect(NEEDS_TARGETS).toContain(type);
    expect(parseJobsToday({ jobs: [], needs_you: [item(type)] }).needsYou[0].target.type).toBe(type);
  });
  it.each(todayTypes)("Today's own list, which draws the cards and their links (target-path.ts), knows %s", (type) => expect(TARGET_TYPES).toContain(type));
  it("keeps an item with a word nobody knows yet, without a link, says so in the log, and keeps the rest", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    expect(parseJobsToday({ jobs: [], needs_you: [item("next_year"), item("lead")] }).needsYou.map((n) => n.target.type)).toEqual(["unknown", "lead"]);
    expect(warn).toHaveBeenCalledTimes(1);
  });
});
