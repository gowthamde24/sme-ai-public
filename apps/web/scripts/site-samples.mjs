#!/usr/bin/env node
// Prepares the website's sample calls from C1's private samples manifest (reports/site-samples-manifest-1dec.json, version 2):
//   node scripts/site-samples.mjs <C1's manifest.json> [output folder, default public/samples] [--with-caller-number]
// It copies the recommended audio of each sample into the output folder and writes the site's own `manifest.json` (version 1, with direction, business_type and voices).
// A sample marked do_not_publish_until_lifted_per_file_by_planner is never copied: the planner lifts that mark in C1's manifest, file by file. A sample whose words depend on the caller-number fix
// (depends_on_caller_number_fix) is left out too, unless --with-caller-number says that fix is live.
// THE FILES THIS MAKES ARE NEVER COMMITTED (public/samples/.gitignore). Building the website image with them there PUBLISHES them: the owner's release yes first. The page shows them only with SAMPLE_CALLS=1.
import { copyFileSync, existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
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
/**
 * C1's manifest v9 gives ~30 samples a file-code for a title ("restaurant-table-te-c") and three Marathi voices an internal id ("neha_mr_narration"). The page must never show either: a title that is only a file code becomes the plain name of
 * what the call is about (by the id with its language, address-variant and version words taken off), else the card's kind; a voice id with underscores becomes its first name.
 */
export const STEM_TITLE = {
  "restaurant-table": "Restaurant: table booking", "testdrive-followup": "Car showroom: test drive follow-up", "insurance-renewal": "Insurance: policy renewal", "clinic-appointment": "Clinic: appointment",
  tailor: "Tailor shop", "course-followup": "Coaching: course follow-up", electricals: "Electrical shop", yoga: "Yoga class", bakery: "Bakery", tuition: "Tuition centre", tyres: "Tyre shop",
  "hr-screening": "HR: candidate screening", "wholesale-order": "Wholesale: order", "salon-bridal": "Salon: bridal booking", "college-mba-admission": "College: MBA admission",
  "realestate-sitevisit": "Real estate: site visit", "realestate-flat": "Real estate: flat enquiry", mobile: "Mobile shop", dental: "Dental clinic", acservice: "AC service", fitness: "Fitness centre",
  driving: "Driving school", "saree-shop": "Saree shop", garments: "Garments shop", restaurant: "Restaurant", salon: "Salon", coaching: "Coaching centre", autoservice: "Auto service", clinic: "Clinic", insurance: "Insurance office", shop: "Shop",
};
const CARD_TITLE = { textile: "Textile shop", clinic: "Clinic", education: "Education", real_estate: "Real estate", restaurant: "Restaurant", salon: "Salon", retail: "Shop", auto: "Auto service", insurance: "Insurance", services: "Services", fitness: "Fitness", hr: "HR", wholesale: "Wholesale", food: "Food", electronics: "Electronics" };
const stemOf = (id) => {
  const parts = String(id).replace(/-v\d+$/, "").split("-");
  const at = parts.findIndex((p) => /^(te|hi|ta|ml|mr|en|kn)$/.test(p));
  return (at > 0 ? parts.slice(0, at) : parts).join("-");
};
const isFileCode = (t) => typeof t === "string" && /^[a-z0-9]+(?:[-_][a-z0-9]+)+$/.test(t.trim());
export const titleOf = (s) => (isFileCode(s.title) || !cleanTitle(s.title) ? (STEM_TITLE[stemOf(s.id)] ?? CARD_TITLE[s.card] ?? cleanTitle(s.card)) : cleanTitle(s.title));
/** "neha_mr_narration" -> "Neha"; a plain name is kept. */
export const voiceName = (n) => (/^[a-z]+(?:_[a-z0-9]+)+$/.test(n) ? n.split("_")[0].charAt(0).toUpperCase() + n.split("_")[0].slice(1) : n);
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
  const voices = (Array.isArray(s.voices) ? s.voices : []).flatMap((v) => ((v?.role === "assistant" || v?.role === "customer") && typeof v.name === "string" ? [{ role: v.role, name: voiceName(v.name), tuned: s.tuned?.[v.role] === true }] : []));
  const title = titleOf(s);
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

/**
 * `languages` (3 Dec 2026, owner: "remove all other voices, except English and Telugu"): only the sample calls in these languages go into the release, whatever else C1's manifest marks ready. A sample in another language is left out with the reason
 * "not in this release" (its sound file is never copied, so it is never baked and never public). Absent = every language.
 */
export function convertManifest(json, options) {
  const entries = [];
  const skipped = [];
  const only = Array.isArray(options?.languages) && options.languages.length > 0 ? options.languages : null;
  for (const s of Array.isArray(json?.samples) ? json.samples : []) {
    if (only && !only.includes(s?.language)) {
      skipped.push([s?.id, "not in this release (language)"]);
      continue;
    }
    const r = convertSample(s, options);
    if (r.entry) entries.push({ entry: r.entry, source: r.source });
    else skipped.push([s?.id, r.skip]);
  }
  return { manifest: { version: 1, samples: entries.map((e) => e.entry) }, files: entries.map((e) => [e.source, `${e.entry.file}`]), skipped };
}

const isMain = (() => {
  try {
    return Boolean(process.argv[1]) && realpathSync(resolve(process.argv[1])) === realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
})();
if (isMain) {
  const args = process.argv.slice(2).filter((a) => !a.startsWith("--"));
  const withCallerNumber = process.argv.includes("--with-caller-number");
  const withOutgoing = process.argv.includes("--with-outgoing");
  const langArg = process.argv.find((a) => a.startsWith("--languages="));
  const languages = langArg ? langArg.slice("--languages=".length).split(",").map((x) => x.trim()).filter(Boolean) : null;
  if (languages && languages.some((l) => !LANGS.includes(l))) {
    console.error(`--languages takes site language codes (${LANGS.join(", ")})`);
    process.exit(2);
  }
  const [from, to] = args;
  if (!from || !existsSync(from)) {
    console.error("use: node scripts/site-samples.mjs <C1's samples manifest.json> [output folder] [--with-caller-number] [--with-outgoing] [--languages=te,en]");
    process.exit(2);
  }
  const web = resolve(dirname(fileURLToPath(import.meta.url)), "..");
  const out = to ? resolve(to) : join(web, "public", "samples");
  mkdirSync(out, { recursive: true });
  // an old-format audio path starts with ~/; a flat `file` is next to C1's manifest
  const home = (p) => (p.startsWith("~/") ? join(homedir(), p.slice(2)) : p.includes("/") ? p : join(dirname(resolve(from)), p));
  const { manifest, files, skipped } = convertManifest(JSON.parse(readFileSync(from, "utf8")), { withCallerNumber, withOutgoing, languages, audioOf: home });
  const missing = files.filter(([src]) => !existsSync(src));
  const kept = manifest.samples.filter((e) => !missing.some(([, f]) => f === e.file));
  for (const [src, f] of files) if (existsSync(src)) copyFileSync(src, join(out, f));
  writeFileSync(join(out, "manifest.json"), `${JSON.stringify({ version: 1, samples: kept }, null, 1)}\n`);
  console.log(`${kept.length} samples written to ${out}; ${skipped.length} left out (${skipped.map(([i, why]) => `${i}: ${why}`).join("; ")}); ${missing.length} without an audio file.`);
  console.log("These files are NOT committed. Building the website with them publishes them: the owner's release yes first. The page shows them only with SAMPLE_CALLS=1.");
}
