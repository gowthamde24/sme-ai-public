import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

/**
 * CI must be green without a rerun (planner, 5 Dec 2026). Two rules that keep it so, both about WAITING in a test:
 *  1. ONE wait limit for the whole suite: `asyncUtilTimeout` and `testTimeout` are set once (vitest.setup.ts and vitest.config.mts). A file that sets its own (it was 5 s in three files, below the global 8 s)
 *     only makes that file the flaky one on a busy runner.
 *  2. The global values are not lowered by accident: the find and waitFor helpers wait at least 5 s, a test at least 20 s.
 */
const WEB = path.resolve(import.meta.dirname, "..");
const read = (f: string) => fs.readFileSync(path.join(WEB, f), "utf8");
const testFiles = (dir: string): string[] =>
  fs.readdirSync(path.join(WEB, dir), { withFileTypes: true }).flatMap((e) => {
    const rel = path.join(dir, e.name);
    if (e.isDirectory()) return e.name === "node_modules" || e.name === ".next" ? [] : testFiles(rel);
    return /\.test\.tsx?$/.test(e.name) && rel !== path.join("test", "ci-stability.test.ts") ? [rel] : [];
  });

describe("the test suite waits the same way everywhere (stable CI)", () => {
  it("no test file sets its own findBy/waitFor limit: the one global value applies", () => {
    const own = ["app", "components", "lib", "design", "i18n", "test", "hooks"].filter((d) => fs.existsSync(path.join(WEB, d))).flatMap(testFiles).filter((f) => /asyncUtilTimeout/.test(read(f)));
    expect(own, "these files set asyncUtilTimeout themselves (remove it: vitest.setup.ts has the global one)").toEqual([]);
  });
  it("the global limits are generous: waits 5 s or more, a test 20 s or more", () => {
    const wait = Number(/asyncUtilTimeout:\s*([\d_]+)/.exec(read("vitest.setup.ts"))?.[1]?.replaceAll("_", ""));
    const test = Number(/testTimeout:\s*([\d_]+)/.exec(read("vitest.config.mts"))?.[1]?.replaceAll("_", ""));
    expect(wait).toBeGreaterThanOrEqual(5000);
    expect(test).toBeGreaterThanOrEqual(20_000);
  });
});
