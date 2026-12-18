// One slow web test must not hide behind the 8 s async timeout (planner, 18 Nov 2026). Reads a vitest JSON report and fails when any single test took longer than the limit (3 s)
// unless it is in scripts/slow-tests-baseline.json (today's slow ones, each with the time it may take: a ratchet, the list only shrinks).
//   npx vitest run --reporter=default --reporter=json --outputFile=vitest-report.json && node scripts/check-slow-tests.mjs vitest-report.json
//   node scripts/check-slow-tests.mjs vitest-report.json --write-baseline     (rewrites the baseline from this report: only to shrink it, or at the start)
//   node scripts/check-slow-tests.mjs vitest-report.json --confirm            (CI: a test over the limit fails only if it is slow AGAIN when its file runs once more on its own, 18 Dec 2026:
//     on a busy runner one random test absorbs a GC pause or a background chunk compile and took 5 s; a really slow test is slow twice, noise is not)
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const LIMIT_MS = 3000;
const COLD_FIRST = 2; // the first test of a file may take COLD_FIRST x the limit: the file's modules and first render are cold (planner, 19 Nov: a check that fails at random is a flake)
const GRACE = 2; // a baselined test may be up to 2x its recorded time before it fails (CI machines differ)
const BASELINE_FROM_MS = 1500; // the baseline also holds the tests above this: a test at 2.5 s here may be 3.5 s on a busy runner
const here = dirname(fileURLToPath(import.meta.url));
const baselinePath = join(here, "slow-tests-baseline.json");
const report = process.argv[2];
if (!report) {
  console.error("usage: node scripts/check-slow-tests.mjs <vitest-report.json> [--write-baseline]");
  process.exit(2);
}
/** The tests of a vitest JSON report above BASELINE_FROM_MS: their time, full name, and which were the first of their file. */
function measure(path) {
  const results = JSON.parse(readFileSync(path, "utf8")).testResults ?? [];
  // a test is keyed by its file and a short hash of its full name (never the words: a test name may mention what other guards forbid anywhere in the repository)
  const names = {};
  const first = new Set(); // keys of the first test of each file
  const slow = {};
  for (const file of results) {
    let isFirst = true;
    for (const t of file.assertionResults ?? []) {
      const wasFirst = isFirst;
      isFirst = false;
      if ((t.duration ?? 0) > BASELINE_FROM_MS) {
        const key = `${file.name.split("/apps/web/")[1] ?? file.name} > #${createHash("sha1").update(t.fullName).digest("hex").slice(0, 10)}`;
        slow[key] = Math.round(t.duration);
        names[key] = t.fullName;
        if (wasFirst) first.add(key);
      }
    }
  }
  return { slow, names, first };
}
const { slow, names, first } = measure(report);
if (process.argv.includes("--write-baseline")) {
  const sorted = Object.fromEntries(Object.entries(slow).sort(([a], [b]) => a.localeCompare(b)));
  writeFileSync(baselinePath, JSON.stringify({ note: `Web tests slower than ${BASELINE_FROM_MS} ms when this was written (ms). A test NOT on this list that takes more than ${LIMIT_MS} ms fails CI; these may take up to ${GRACE}x their time. Make one faster, then remove it (the list only shrinks).`, limit_ms: LIMIT_MS, tests: sorted }, null, 1) + "\n");
  console.log(`baseline written: ${Object.keys(sorted).length} slow tests`);
  process.exit(0);
}
const baseline = existsSync(baselinePath) ? JSON.parse(readFileSync(baselinePath, "utf8")).tests ?? {} : {};
const tooSlow = (key, ms, firsts) => (key in baseline ? ms > baseline[key] * GRACE : ms > (firsts.has(key) ? LIMIT_MS * COLD_FIRST : LIMIT_MS));
let bad = Object.entries(slow).filter(([key, ms]) => tooSlow(key, ms, first));
let cleared = 0;
if (bad.length && process.argv.includes("--confirm")) {
  // run each offender's FILE once more on its own (the whole file, so a cold first test is still the first) and keep only the tests that are slow again
  const files = [...new Set(bad.map(([key]) => key.split(" > #")[0]))];
  console.log(`slow-test check: ${bad.length} test(s) over the limit; running ${files.length} file(s) once more to tell a slow test from a busy runner`);
  const again = "slow-tests-confirm.json";
  const run = spawnSync("npx", ["vitest", "run", ...files, "--reporter=json", `--outputFile=${again}`], { stdio: ["ignore", "ignore", "inherit"], shell: false });
  if (run.status === 0 && existsSync(again)) {
    const second = measure(again);
    for (const [key, ms] of bad) console.log(`  ${ms} ms, then ${second.slow[key] ?? `under ${BASELINE_FROM_MS}`} ms  ${key}`);
    const before = bad.length;
    bad = bad.filter(([key]) => key in second.slow && tooSlow(key, second.slow[key], second.first)).map(([key, ms]) => [key, Math.min(ms, second.slow[key])]);
    cleared = before - bad.length;
  } else {
    console.error("slow-test check: the second run did not finish cleanly; the first run's result stands");
  }
}
if (bad.length) {
  console.error(`${bad.length} web test(s) took longer than ${LIMIT_MS} ms (a slow UI test hides behind the 8 s wait): make them faster, do not add them to the baseline.`);
  for (const [key, ms] of bad.sort((a, b) => b[1] - a[1])) console.error(`  ${ms} ms  ${key}  ${names[key]}${key in baseline ? `  (baseline ${baseline[key]} ms)` : ""}`);
  process.exit(1);
}
console.log(`slow-test check: ok (${Object.keys(slow).length} above ${BASELINE_FROM_MS} ms, all within the baseline or under ${LIMIT_MS} ms${cleared ? `; ${cleared} cleared on a second run` : ""})`);
