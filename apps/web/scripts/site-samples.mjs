#!/usr/bin/env node
// Prepares the website's sample calls from C1's private samples manifest (reports/site-samples-manifest-1dec.json, version 2):
//   node scripts/site-samples.mjs <C1's manifest.json> [output folder, default public/samples] [--with-caller-number]
// It copies the recommended audio of each sample into the output folder and writes the site's own `manifest.json` (version 1, with direction, business_type and voices).
// A sample marked do_not_publish_until_lifted_per_file_by_planner is never copied: the planner lifts that mark in C1's manifest, file by file. A sample whose words depend on the caller-number fix
// (depends_on_caller_number_fix) is left out too, unless --with-caller-number says that fix is live.
// THE FILES THIS MAKES ARE NEVER COMMITTED (public/samples/.gitignore). Building the website image with them there PUBLISHES them: the owner's release yes first. The page shows them only with SAMPLE_CALLS=1.
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

/** C1's free-text business words -> the pack's type ids the website has a word for (lib/site/sample-types.json). A word not listed here gives a sample no business-type label. */
export const TYPE_OF = { clinic: "clinic", education: "education", "real estate": "real_estate", restaurant: "general_business", salon: "general_business", textile: "textiles", "wholesale trader": "wholesale_b2b", "car dealership": "auto_dealer", insurance: "insurance_loans" };
const LANGS = ["te", "en", "hi", "kn", "ta"];
/** The plain voice ids that have a tuned preset (lib/site/tuned-voices.json): only these are marked `tuned` in the site's manifest, so a card never calls any other voice tuned. */
const TUNED = new Set(JSON.parse(readFileSync(resolve(dirname(fileURLToPath(import.meta.url)), "../lib/site/tuned-voices.json"), "utf8")).voices);
const slug = (v) => typeof v === "string" && /^[a-z0-9-]{1,60}$/.test(v);

/** One entry of C1's manifest -> the site's entry, or the reason it is left out. Pure. */
export function convertSample(s, { withCallerNumber = false, audioOf = (x) => x } = {}) {
  if (!s || typeof s !== "object" || !slug(s.id)) return { skip: "bad id" };
  if (s.do_not_publish_until_lifted_per_file_by_planner === true) return { skip: "not lifted by the planner" };
  if (s.depends_on_caller_number_fix === true && !withCallerNumber) return { skip: "depends on the caller-number fix" };
  const kind = s.recommended_for_site === "fast" ? "fast" : "real";
  const audio = s.audio?.[kind];
  const direction = s.direction === "outgoing" ? "outgoing" : s.direction === "incoming" ? "incoming" : null;
  if (!audio?.file || !(audio.seconds > 0) || !direction || !LANGS.includes(s.language) || !Array.isArray(s.transcript) || s.transcript.length === 0) return { skip: "incomplete" };
  const voices = ["assistant", "customer"].flatMap((role) => (typeof s.voices?.[role]?.name === "string" ? [{ role, name: s.voices[role].name, tuned: typeof s.voices[role].voice_code === "string" && TUNED.has(s.voices[role].voice_code) }] : []));
  const out = {
    id: s.id,
    language: s.language,
    direction,
    title: { en: String(s.title ?? "") },
    file: `${s.id}.mp3`,
    seconds: audio.seconds,
    transcript: s.transcript.map((l) => ({ who: l.who, start_s: l.start_s, end_s: l.end_s, text: l.text })),
    voices,
  };
  if (TYPE_OF[s.business_type]) out.business_type = TYPE_OF[s.business_type];
  return { entry: out, source: audioOf(audio.file) };
}

export function convertManifest(json, options) {
  const entries = [];
  const skipped = [];
  for (const s of Array.isArray(json?.samples) ? json.samples : []) {
    const r = convertSample(s, options);
    if (r.entry) entries.push({ entry: r.entry, source: r.source });
    else skipped.push([s?.id, r.skip]);
  }
  return { manifest: { version: 1, samples: entries.map((e) => e.entry) }, files: entries.map((e) => [e.source, `${e.entry.file}`]), skipped };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2).filter((a) => !a.startsWith("--"));
  const withCallerNumber = process.argv.includes("--with-caller-number");
  const [from, to] = args;
  if (!from || !existsSync(from)) {
    console.error("use: node scripts/site-samples.mjs <C1's samples manifest.json> [output folder] [--with-caller-number]");
    process.exit(2);
  }
  const web = resolve(dirname(fileURLToPath(import.meta.url)), "..");
  const out = to ? resolve(to) : join(web, "public", "samples");
  mkdirSync(out, { recursive: true });
  const home = (p) => (p.startsWith("~/") ? join(homedir(), p.slice(2)) : p);
  const { manifest, files, skipped } = convertManifest(JSON.parse(readFileSync(from, "utf8")), { withCallerNumber, audioOf: home });
  const missing = files.filter(([src]) => !existsSync(src));
  const kept = manifest.samples.filter((e) => !missing.some(([, f]) => f === e.file));
  for (const [src, f] of files) if (existsSync(src)) copyFileSync(src, join(out, f));
  writeFileSync(join(out, "manifest.json"), `${JSON.stringify({ version: 1, samples: kept }, null, 1)}\n`);
  console.log(`${kept.length} samples written to ${out}; ${skipped.length} left out (${skipped.map(([i, why]) => `${i}: ${why}`).join("; ")}); ${missing.length} without an audio file.`);
  console.log("These files are NOT committed. Building the website with them publishes them: the owner's release yes first. The page shows them only with SAMPLE_CALLS=1.");
}
