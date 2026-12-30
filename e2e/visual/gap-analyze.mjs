// Reads what gap-profile.mjs wrote (fetch.json, eld.json, the .cpuprofile) and prints, for a window of the run, the functions with the most self time and who called the biggest of them.
//   node e2e/visual/gap-analyze.mjs [DIR] [fromMs toMs]       (ms on the server's clock; without them: the last 4 s before the end of the run, which is the last reload)
import { existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";

const DIR = path.resolve(process.argv[2] || "/Volumes/Stack19/stack19/v2-overnight/gap-profile");
const eld = JSON.parse(readFileSync(path.join(DIR, "eld.json"), "utf8"));
const file = readdirSync(DIR).find((f) => f.endsWith(".cpuprofile"));
const p = JSON.parse(readFileSync(path.join(DIR, file), "utf8"));
const runEnd = eld.series.at(-1).t; // the server's clock at the last tick
let total = 0;
for (const d of p.timeDeltas) total += d / 1000;
const offset = runEnd - total; // the profile's end is the server's end
// the window: a name from windows.json (A1, B2, ...) or two numbers; the default is the first reload of kind B (six prefetches), then A3
const fetched = JSON.parse(readFileSync(path.join(DIR, "fetch.json"), "utf8"));
const wins = JSON.parse(readFileSync(path.join(DIR, "windows.json"), "utf8")).map((w) => ({ ...w, a: w.from - fetched.origin, b: w.to - fetched.origin }));
const pick = process.argv[3] && /^[AB]\d$/.test(process.argv[3]) ? wins.find((w) => w.name.startsWith(process.argv[3])) : null;
const from = pick ? pick.a : process.argv[3] ? Number(process.argv[3]) : wins.find((w) => w.name.startsWith("A3")).a;
const to = pick ? pick.b : process.argv[4] ? Number(process.argv[4]) : from + 4200;
const byId = new Map(p.nodes.map((n) => [n.id, n]));
const parent = new Map();
for (const n of p.nodes) for (const c of n.children ?? []) parent.set(c, n.id);
const name = (id) => {
  const cf = byId.get(id).callFrame;
  return `${cf.functionName || "(anonymous)"}  ${cf.url.replace(/^.*\/(apps\/web\/|\.next\/server\/|node_modules\/)/, "$1")}:${cf.lineNumber + 1}`;
};
const self = new Map();
const callers = new Map();
let t = 0;
let sampled = 0;
p.samples.forEach((id, i) => {
  const dt = (p.timeDeltas[i] ?? 0) / 1000;
  t += dt;
  const at = offset + t;
  if (at < from || at > to) return;
  sampled += dt;
  const k = name(id);
  self.set(k, (self.get(k) ?? 0) + dt);
  if (/readFileUtf8|dlopen|wrapSafe/.test(k)) {
    const chain = [];
    for (let q = parent.get(id), n = 0; q && n < 6; q = parent.get(q), n++) chain.push(name(q).split("  ")[0] + "@" + name(q).split("  ")[1]?.split("/").pop());
    const ck = `${k.split("  ")[0]} <- ${chain.slice(0, 5).join(" <- ")}`;
    callers.set(ck, (callers.get(ck) ?? 0) + dt);
  }
});
console.log(`window ${Math.round(from)}-${Math.round(to)} ms of the server's clock: ${Math.round(sampled)} ms sampled`);
const idle = self.get("(idle)  :0") ?? 0;
console.log(`idle ${Math.round(idle)} ms, busy ${Math.round(sampled - idle)} ms`);
const snippet = (id) => {
  const cf = byId.get(id).callFrame;
  const f = cf.url.replace("file://", "");
  if (!f || !existsSync(f)) return "";
  const lines = readFileSync(f, "utf8").split("\n");
  return (lines[cf.lineNumber] ?? "").slice(cf.columnNumber, cf.columnNumber + 170).replace(/\s+/g, " ");
};
const idOf = new Map();
for (const n of p.nodes) idOf.set(name(n.id), n.id);
for (const [k, v] of [...self.entries()].filter(([k]) => !/^\((idle)\)/.test(k)).sort((a, b) => b[1] - a[1]).slice(0, 12)) console.log(`${String(Math.round(v)).padStart(7)} ms  ${k}${idOf.has(k) ? "\n           > " + snippet(idOf.get(k)) : ""}`);
console.log("\nwho calls the file reads / loads in this window:");
for (const [k, v] of [...callers.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6)) console.log(`${String(Math.round(v)).padStart(7)} ms  ${k}`);
