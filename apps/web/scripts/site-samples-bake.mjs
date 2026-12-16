#!/usr/bin/env node
// Bakes the website's sample calls into a RELEASE BUILD TREE (planner's decision, 2 Dec 2026: "baked into the sme-site image from a local folder outside git").
//   node scripts/site-samples-bake.mjs <release tree> [folder, default ~/Desktop/stack19-samples/site-built]
// <release tree> is the throwaway extract of `git archive <release commit>` that `gcloud builds submit` uploads (docs/runbooks/landing-prod-deploy-by-hand.md step 1). The folder holds the ready files
// (`manifest.json` in the site's own format + the .mp3 it names: what `scripts/landing-samples-build.mjs` writes). This copies them into <release tree>/apps/web/sample-audio/ (NOT under public/: no file has an address; the page gets a sound only through
// /listen/{id}, lib/site/sample-audio.ts) and writes `play.seed` there, the random key this image signs its one-minute tickets with.
// GUARDS (each one refuses with a reason, nothing is copied): the tree must be a plain extract (no .git: a working copy is never a build tree, so nothing can be committed from it); the folder must exist,
// sit OUTSIDE the tree and outside any git working copy; it holds only manifest.json and .mp3 files, every .mp3 is named by the manifest and every file the manifest names is there; the manifest has no
// do_not_publish mark; sizes are sane. The tree's sample-audio/.gitignore is removed from the TREE (the upload tool must not read it as a reason to skip the audio); the repository's own copy is untouched.
// BAKING PUTS THE CALLS ON THE WEBSITE once SAMPLE_CALLS=1: anybody may play them. The owner's release yes comes first. Removal = delete the files here and redeploy.
import { randomBytes } from "node:crypto";
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

/** The folder `site-samples.mjs` writes (the site's own manifest.json, version 1, plus the .mp3 it names). It is NOT C1's own folder `site-release` (that holds C1's manifest, version 2, with the files that are not ready too). */
export const DEFAULT_FOLDER = join(homedir(), "Desktop", "stack19-samples", "site-built");
const MAX_FILE = 5 * 1024 * 1024;
const MAX_ALL = 40 * 1024 * 1024;
const NAME = /^[a-z0-9-]{1,60}\.mp3$/;

const insideGit = (dir) => {
  for (let d = resolve(dir); ; d = dirname(d)) {
    if (existsSync(join(d, ".git"))) return true;
    if (dirname(d) === d) return false;
  }
};

/** Checks everything and returns { ok: true, files } or { ok: false, reason }. Writes nothing. */
/** "te:18,en:4" -> { te: 18, en: 4 }, or null when it is not that shape. */
export function parseExpect(text) {
  if (typeof text !== "string" || !/^[a-z]{2}:\d{1,3}(,[a-z]{2}:\d{1,3})*$/.test(text)) return null;
  return Object.fromEntries(text.split(",").map((p) => [p.slice(0, 2), Number(p.slice(3))]));
}

/** @param {string} tree @param {string} folder @param {Record<string, number> | null} [expect] */
export function checkBake(tree, folder, expect = null) {
  if (!tree || !existsSync(tree) || !statSync(tree).isDirectory()) return { ok: false, reason: "the release tree is not a folder" };
  const real = realpathSync(tree);
  if (existsSync(join(real, ".git"))) return { ok: false, reason: "the release tree has a .git: it must be a plain extract of `git archive`, never a working copy" };
  if (!existsSync(join(real, "apps", "web", "sample-audio"))) return { ok: false, reason: "the release tree has no apps/web/sample-audio (a release older than the protected sample route is baked with its own copy of this script)" };
  if (!folder || !existsSync(folder) || !statSync(folder).isDirectory()) return { ok: false, reason: `the samples folder does not exist: ${folder}` };
  const from = realpathSync(folder);
  if (from === real || from.startsWith(real + sep) || real.startsWith(from + sep)) return { ok: false, reason: "the samples folder and the release tree must be separate folders" };
  if (insideGit(from)) return { ok: false, reason: "the samples folder is inside a git working copy: it must be outside git" };
  const names = readdirSync(from);
  const stray = names.filter((n) => n !== "manifest.json" && !NAME.test(n));
  if (stray.length) return { ok: false, reason: `only manifest.json and .mp3 files may be in the folder; found: ${stray.slice(0, 5).join(", ")}` };
  if (!names.includes("manifest.json")) return { ok: false, reason: "no manifest.json in the folder" };
  let manifest;
  try {
    manifest = JSON.parse(readFileSync(join(from, "manifest.json"), "utf8"));
  } catch {
    return { ok: false, reason: "manifest.json is not readable JSON" };
  }
  if (!manifest || manifest.version !== 1 || !Array.isArray(manifest.samples) || manifest.samples.length === 0) return { ok: false, reason: "manifest.json is not the site's version 1 with at least one sample" };
  if (JSON.stringify(manifest).includes("do_not_publish")) return { ok: false, reason: "the manifest carries a do_not_publish mark: that file was not lifted" };
  const named = new Set();
  for (const s of manifest.samples) {
    if (!s || typeof s.file !== "string" || !NAME.test(s.file)) return { ok: false, reason: "a sample names a file that is not a plain .mp3 name" };
    if (!names.includes(s.file)) return { ok: false, reason: `the manifest names ${s.file}, which is not in the folder` };
    named.add(s.file);
  }
  // the release's own numbers (`--expect=te:18,en:4`): the languages and how many of each, exactly. A language that is not named is refused too, so a sample that must not go out (a language taken off the site) can never ride along
  if (expect) {
    const count = {};
    for (const s of manifest.samples) count[s.language] = (count[s.language] ?? 0) + 1;
    const same = Object.keys(expect).length === Object.keys(count).length && Object.entries(expect).every(([l, n]) => count[l] === n);
    if (!same) return { ok: false, reason: `the release must hold ${Object.entries(expect).map(([l, n]) => `${l} ${n}`).join(", ")} but the manifest has ${Object.entries(count).map(([l, n]) => `${l} ${n}`).join(", ")}` };
  }
  const unnamed = names.filter((n) => n !== "manifest.json" && !named.has(n));
  if (unnamed.length) return { ok: false, reason: `these .mp3 files are not named by the manifest: ${unnamed.slice(0, 5).join(", ")}` };
  let all = 0;
  for (const n of names) {
    const size = statSync(join(from, n)).size;
    if (size === 0 || size > MAX_FILE) return { ok: false, reason: `${n} is empty or over 5 MB` };
    all += size;
  }
  if (all > MAX_ALL) return { ok: false, reason: "the files add up to more than 40 MB" };
  return { ok: true, from, into: join(real, "apps", "web", "sample-audio"), files: names.sort(), bytes: all };
}

/** Copies after every check passed. Returns the same shape as checkBake. */
/** @param {string} tree @param {string} folder @param {Record<string, number> | null} [expect] */
export function bake(tree, folder, expect = null) {
  const c = checkBake(tree, folder, expect);
  if (!c.ok) return c;
  mkdirSync(c.into, { recursive: true });
  rmSync(join(c.into, ".gitignore"), { force: true }); // from the extract only
  for (const n of c.files) copyFileSync(join(c.from, n), join(c.into, n));
  writeFileSync(join(c.into, "play.seed"), `${randomBytes(32).toString("hex")}\n`); // the same key for every copy of this one image
  return c;
}

// the real paths are compared: a temp folder on macOS is /var/... but the module is /private/var/..., which once made this script do NOTHING and print nothing (3 Dec 2026 rehearsal)
const isMain = (() => {
  try {
    return Boolean(process.argv[1]) && realpathSync(fileURLToPath(import.meta.url)) === realpathSync(resolve(process.argv[1]));
  } catch {
    return false;
  }
})();
if (isMain) {
  const rest = process.argv.slice(2);
  const [tree, folder = DEFAULT_FOLDER] = rest.filter((a) => !a.startsWith("--"));
  const expectArg = rest.find((a) => a.startsWith("--expect="));
  const expect = expectArg ? parseExpect(expectArg.slice("--expect=".length)) : null;
  if (expectArg && expect === null) {
    console.error("STOP: --expect takes the shape te:18,en:4");
    process.exit(1);
  }
  const out = bake(tree, folder, expect);
  if (!out.ok) {
    console.error(`STOP: ${out.reason}`);
    process.exit(1);
  }
  console.log(`Baked ${out.files.length - 1} sound files and manifest.json (${(out.bytes / 1048576).toFixed(1)} MB) into ${out.into}`);
  console.log("The website plays them once the image is live with SAMPLE_CALLS=1 (no file has an address). Removal = delete the folder's files and redeploy.");
}
