// Fails when the web calls the API at a path (or with a method) the API does not have. `npm run audit:api-calls`; in CI it is a step of `hygiene`, which always runs.
//
// The API's half is packages/contracts/api_routes.txt (a test of the API keeps it equal to the app: services/ai-api/tests/test_api_routes_list.py); the web's half is read from the source here.
// 23 Dec 2026: "Cancel" of a waiting chat message called a path that did not exist, so it said "not possible yet" and the message could still go out. Every unit test was green: each side was tested alone.
// `--list` prints every call the web makes.
import fs from "node:fs";
import path from "node:path";

import { parseEnv, parseRoutes, problems } from "./match.mjs";
import { traceApiCalls } from "./trace.mjs";

const WEB = path.resolve(import.meta.dirname, "../..");
const REPO = path.resolve(WEB, "../..");
const read = (p) => fs.readFileSync(path.join(REPO, p), "utf8");

const t0 = Date.now();
const trace = traceApiCalls({ root: WEB, repo: REPO });
if (process.argv.includes("--list")) {
  for (const c of trace.calls) console.log(`${c.method} ${c.path}  <- ${c.from[0][0]}`);
}
const routes = parseRoutes(read("packages/contracts/api_routes.txt"));
const exceptions = JSON.parse(fs.readFileSync(path.join(import.meta.dirname, "exceptions.json"), "utf8"));
const found = problems({ calls: trace.calls, routes, exceptions, env: parseEnv(read("deploy/settings/production/web.env")) });
// the check must not go blind quietly: what it could not follow is an error too
for (const m of trace.missed) found.push(`NOT REACHED  the trace did not get to this call: ${m}`);
for (const u of trace.unfollowed) found.push(`NOT FOLLOWED  the path is built in a way the trace cannot read: ${u}`);
for (const c of trace.capped) found.push(`TOO MANY  more different addresses than the trace counts: ${c}`);
if (trace.calls.length < 800 || routes.length < 1000) found.push(`only ${trace.calls.length} calls and ${routes.length} routes: the check has gone blind`);

console.log(`api calls: ${trace.calls.length} calls of the web, ${routes.length} routes of the API, ${exceptions.length} exceptions (${((Date.now() - t0) / 1000).toFixed(1)} s, ${Math.round(process.memoryUsage().rss / 1e6)} MB)`);
if (found.length > 0) {
  console.error(`\n${found.join("\n\n")}\n\n${found.length} problem(s). Fix the call or the route; an exception needs its name and a reason in apps/web/scripts/api-calls/exceptions.json.`);
  process.exit(1);
}
