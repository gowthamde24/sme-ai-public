#!/usr/bin/env node
// Prepares the landing page's compact sample cards for a release build (owner, 10 Dec 2026):
//   node scripts/landing-samples-build.mjs <the samples folder with manifest.json> [output folder, default ~/Desktop/stack19-samples/site-landing] [--all]
// Reads the private review folder's manifest.json (one entry per file: language, slot, direction, voices, `approved`), keeps only the entries marked `approved: true` (`--all` keeps the others too, for a preview),
// encodes each sound file small (mono, 24 kHz, 40 kbps mp3, about 0.3 MB for a minute) and writes the site's manifest.json (version 1) next to them. The output folder is then what `scripts/site-samples-bake.mjs`
// copies into a release tree, or what is copied into apps/web/public/samples/ for a local build. THE FILES THIS MAKES ARE NEVER COMMITTED. Building the website with them publishes them; the page shows them only with SAMPLE_CALLS=1.
// Flipping a file to approved later = change the mark in the review manifest and run this again.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

/** The ten slots, in order: the kind of business of each (the page's words for it are in lib/site/landing-samples-data.json). */
export const KINDS = ["saree", "clinic", "dental", "coaching", "restaurant", "salon", "realestate", "car", "course", "insurance"];
const LANGS = ["te", "hi", "en", "kn"];

/** One review-manifest entry -> the site's entry, or the reason it is left out. Pure. */
export function siteEntry(e, { all = false } = {}) {
  if (!e || typeof e !== "object") return { skip: "not an entry" };
  if (e.approved !== true && !all) return { skip: "not approved" };
  const kind = KINDS[Number(e.slot) - 1];
  if (!kind || !LANGS.includes(e.language)) return { skip: "no such slot or language" };
  const seconds = Number(e.audiostat?.dur);
  if (!(seconds > 0) || typeof e.file !== "string") return { skip: "no length or file" };
  const name = e.voices?.assistant?.name;
  const file = `${kind}-${e.language}.mp3`;
  return { entry: { id: `${kind}-${e.language}`, file, language: e.language, kind, slot: Number(e.slot), seconds: Math.round(seconds * 10) / 10, direction: e.direction === "outbound" ? "outgoing" : "incoming", assistant: typeof name === "string" && name ? name : null, approved: e.approved === true }, source: e.file };
}

export function convert(manifest, options) {
  const entries = [];
  const skipped = [];
  for (const e of Array.isArray(manifest?.files) ? manifest.files : []) {
    const r = siteEntry(e, options);
    if (r.entry) entries.push(r);
    else skipped.push([e?.file, r.skip]);
  }
  return { manifest: { version: 1, samples: entries.map((r) => r.entry) }, files: entries.map((r) => [r.source, r.entry.file]), skipped };
}

const isMain = (() => {
  try {
    return Boolean(process.argv[1]) && resolve(process.argv[1]) === fileURLToPath(import.meta.url);
  } catch {
    return false;
  }
})();
if (isMain) {
  const args = process.argv.slice(2).filter((a) => !a.startsWith("--"));
  const [from, to] = args;
  if (!from || !existsSync(join(from, "manifest.json"))) {
    console.error("use: node scripts/landing-samples-build.mjs <folder with manifest.json> [output folder] [--all]");
    process.exit(2);
  }
  const out = resolve(to ?? join(homedir(), "Desktop", "stack19-samples", "site-landing"));
  const web = resolve(dirname(fileURLToPath(import.meta.url)), "..");
  if (out.startsWith(web) || out.startsWith(resolve(web, "..", ".."))) {
    console.error("STOP: the output folder must be outside the repository");
    process.exit(2);
  }
  mkdirSync(out, { recursive: true });
  const { manifest, files, skipped } = convert(JSON.parse(readFileSync(join(from, "manifest.json"), "utf8")), { all: process.argv.includes("--all") });
  for (const [src, f] of files) {
    execFileSync("ffmpeg", ["-v", "error", "-y", "-i", join(from, src), "-ac", "1", "-ar", "24000", "-b:a", "40k", join(out, f)]);
  }
  writeFileSync(join(out, "manifest.json"), `${JSON.stringify(manifest, null, 1)}\n`);
  console.log(`${manifest.samples.length} samples written to ${out}; ${skipped.length} left out.`);
  console.log("These files are NOT committed. Building the website with them publishes them: the owner's release yes first.");
}
