#!/usr/bin/env node
// Prepares the website's voice gallery: copies the listed voices' preview files into public/samples/voices/ and writes its manifest from the product's voice catalogue.
//   node scripts/voice-gallery.mjs <folder with <voice id>.mp3 files> [output folder, default public/samples/voices]
// THE FILES THIS MAKES ARE NEVER COMMITTED (public/samples/.gitignore). Building the website image with them there PUBLISHES them: only with each speech provider's written permission and the owner's release yes.
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const web = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const [from, to] = process.argv.slice(2);
if (!from || !existsSync(from)) {
  console.error("use: node scripts/voice-gallery.mjs <folder with <voice id>.mp3 files>");
  process.exit(2);
}
const catalogue = JSON.parse(readFileSync(resolve(web, "../../services/ai-api/app/conversation/data/voices.json"), "utf8")).catalogue;
const out = to ? resolve(to) : join(web, "public", "samples", "voices");
mkdirSync(out, { recursive: true });
const voices = [];
let missing = 0;
for (const v of catalogue) {
  if (v.listed === false) continue;
  const file = join(from, `${v.id}.mp3`);
  if (!/^[a-z0-9_-]{1,80}$/.test(v.id) || !existsSync(file)) {
    missing += 1;
    continue;
  }
  copyFileSync(file, join(out, `${v.id}.mp3`));
  voices.push({ id: v.id, language: v.language, name: v.name, gender: v.gender });
}
writeFileSync(join(out, "manifest.json"), `${JSON.stringify({ version: 1, voices }, null, 1)}\n`);
console.log(`${voices.length} voices written to ${out}; ${missing} listed voices have no preview file and are left out.`);
console.log("These files are NOT committed. Building the website with them publishes them: providers' written permission and the owner's release yes first. The page shows the gallery only with VOICE_GALLERY=1.");
