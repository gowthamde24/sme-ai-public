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
const LANGS = ["te", "en", "hi", "kn", "ta", "ml", "mr"];
/** C1's `card` (the kind of business of a sample) -> the pack type id the website has a word for (lib/site/sample-types.json). A card not listed gives a sample no business-type label. */
export const CARD_TYPE = { clinic: "clinic", education: "education", real_estate: "real_estate", restaurant: "general_business", salon: "general_business", retail: "general_business", textile: "textiles", wholesale: "wholesale_b2b", insurance: "insurance_loans", auto: "auto_dealer" };
/** "unisex salon (Nila Unisex Salon, invented)" -> "Unisex salon": the made-up business name stays out of the title (it is in the words of the call, under the card's own note that the business is made up). */
const cleanTitle = (v) => {
  const t = String(v ?? "").replace(/\s*\([^)]*\)/g, "").replace(/[-_]+/g, " ").trim();
  return t ? t.charAt(0).toUpperCase() + t.slice(1) : "";
};
/** The plain voice ids that have a tuned preset (lib/site/tuned-voices.json): only these are marked `tuned` in the site's manifest, so a card never calls any other voice tuned. */
const TUNED = new Set(JSON.parse(readFileSync(resolve(dirname(fileURLToPath(import.meta.url)), "../lib/site/tuned-voices.json"), "utf8")).voices);
const slug = (v) => typeof v === "string" && /^[a-z0-9-]{1,60}$/.test(v);

/** One entry of C1's manifest -> the site's entry, or the reason it is left out. Pure. */
export function convertSample(s, { withCallerNumber = false, withOutgoing = false, audioOf = (x) => x } = {}) {
  if (!s || typeof s !== "object" || !slug(s.id)) return { skip: "bad id" };
  if (typeof s.file === "string") return convertFlat(s, { withCallerNumber, withOutgoing, audioOf });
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

/**
 * C1's manifest of 3 Dec 2026 (version 2, one `file` per sample next to the manifest): a sample goes out ONLY when `do_not_publish` is not true (C1 sets it false at the release) AND `publish_ready` is true (false = it waits for
 * the caller-number fix; a manifest without the field falls back to `depends_on`), and an outgoing call only with `withOutgoing` (outgoing calls are not offered yet: nothing about them is published until the planner says). A voice
 * is `tuned` only when C1's `tuned` says so for its role. `product_support` is kept (`coming_soon` for a language the product does not serve for real calls yet); the page decides again from its own list of live languages.
 */
function convertFlat(s, { withCallerNumber, withOutgoing, audioOf }) {
  if (s.do_not_publish === true) return { skip: "do_not_publish is still true" };
  if (s.publish_ready === false) return { skip: `not ready: ${typeof s.blocked_by === "string" ? s.blocked_by : "no reason given"}` };
  if (s.publish_ready === undefined && Array.isArray(s.depends_on) && s.depends_on.includes("caller_number") && !withCallerNumber) return { skip: "depends on the caller-number fix" };
  const direction = s.direction === "outgoing" ? "outgoing" : s.direction === "incoming" ? "incoming" : null;
  if (!direction || !LANGS.includes(s.language) || !(s.seconds > 0) || !/^[A-Za-z0-9._-]{1,80}\.mp3$/.test(s.file) || !Array.isArray(s.transcript) || s.transcript.length === 0) return { skip: "incomplete" };
  if (direction === "outgoing" && !withOutgoing) return { skip: "outgoing calls are not published yet" };
  const voices = (Array.isArray(s.voices) ? s.voices : []).flatMap((v) => ((v?.role === "assistant" || v?.role === "customer") && typeof v.name === "string" ? [{ role: v.role, name: v.name, tuned: s.tuned?.[v.role] === true }] : []));
  const title = cleanTitle(s.title) || cleanTitle(s.card);
  if (!title) return { skip: "no title" };
  const out = {
    id: s.id,
    language: s.language,
    direction,
    title: { en: title },
    file: `${s.id}.mp3`,
    seconds: s.seconds,
    transcript: s.transcript.map((l) => ({ who: l.who, start_s: l.start_s, end_s: l.end_s, text: l.text })),
    voices,
    product_support: s.product_support === "coming_soon" ? "coming_soon" : "live",
  };
  if (CARD_TYPE[s.card]) out.business_type = CARD_TYPE[s.card];
  return { entry: out, source: audioOf(s.file) };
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
  const withOutgoing = process.argv.includes("--with-outgoing");
  const [from, to] = args;
  if (!from || !existsSync(from)) {
    console.error("use: node scripts/site-samples.mjs <C1's samples manifest.json> [output folder] [--with-caller-number] [--with-outgoing]");
    process.exit(2);
  }
  const web = resolve(dirname(fileURLToPath(import.meta.url)), "..");
  const out = to ? resolve(to) : join(web, "public", "samples");
  mkdirSync(out, { recursive: true });
  // an old-format audio path starts with ~/; a flat `file` is next to C1's manifest
  const home = (p) => (p.startsWith("~/") ? join(homedir(), p.slice(2)) : p.includes("/") ? p : join(dirname(resolve(from)), p));
  const { manifest, files, skipped } = convertManifest(JSON.parse(readFileSync(from, "utf8")), { withCallerNumber, withOutgoing, audioOf: home });
  const missing = files.filter(([src]) => !existsSync(src));
  const kept = manifest.samples.filter((e) => !missing.some(([, f]) => f === e.file));
  for (const [src, f] of files) if (existsSync(src)) copyFileSync(src, join(out, f));
  writeFileSync(join(out, "manifest.json"), `${JSON.stringify({ version: 1, samples: kept }, null, 1)}\n`);
  console.log(`${kept.length} samples written to ${out}; ${skipped.length} left out (${skipped.map(([i, why]) => `${i}: ${why}`).join("; ")}); ${missing.length} without an audio file.`);
  console.log("These files are NOT committed. Building the website with them publishes them: the owner's release yes first. The page shows them only with SAMPLE_CALLS=1.");
}
