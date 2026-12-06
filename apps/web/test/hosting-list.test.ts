import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

/**
 * Every environment variable the web reads (`process.env.NAME` in its source) is named in docs/runbooks/hosting-env-and-secrets.md, section "The web". The API's test `tests/test_ce_hosting_files.py` checks the same thing, but it runs only when an API
 * file changes: on 6 Dec 2026 a new web flag (CONNECT_V2_SCREENS) turned main's CI red for two merges because nobody ran it. This copy runs with every web change (the web-tests lane and `make ci-local`), so a new flag cannot be pushed without its row.
 */
const WEB = path.resolve(__dirname, "..");
const DOC = path.resolve(WEB, "../../docs/runbooks/hosting-env-and-secrets.md");
const SKIP_DIRS = new Set(["node_modules", ".next", "test", "scripts", "e2e"]);
const walk = (dir: string): string[] =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    if (e.name.startsWith(".") || SKIP_DIRS.has(e.name)) return [];
    const p = path.join(dir, e.name);
    return e.isDirectory() ? walk(p) : /\.tsx?$/.test(e.name) && !/\.test\./.test(e.name) ? [p] : [];
  });

describe("every variable the web reads is in the hosting runbook", () => {
  it("lists each process.env name used by the web source under 'The web (Cloud Run or Vercel)'", () => {
    const doc = fs.readFileSync(DOC, "utf8");
    const start = doc.indexOf("## The web (Cloud Run or Vercel)");
    expect(start, "the runbook has its web section").toBeGreaterThan(-1);
    const next = doc.indexOf("\n## ", start + 5);
    const listed = new Set([...doc.slice(start, next < 0 ? undefined : next).matchAll(/^\|\s*`([A-Z][A-Z0-9_]+)`/gm)].map((m) => m[1]));
    const used = new Set(walk(WEB).flatMap((f) => [...fs.readFileSync(f, "utf8").matchAll(/process\.env\.([A-Z][A-Z0-9_]+)/g)].map((m) => m[1])));
    used.delete("UPDATE_GOLDEN");
    expect([...used].filter((n) => !listed.has(n)).sort(), "add a row for each of these to docs/runbooks/hosting-env-and-secrets.md (section The web)").toEqual([]);
  });
});
