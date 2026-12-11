import fs from "node:fs";
import path from "node:path";

import { SAMPLE_AUDIO_DIR } from "./sample-audio";
import { isLandingKind, LANDING_LANGS, landingWords, type LandingLang, type LandingSample } from "./landing-samples-types";

/**
 * The landing page's sample calls. SERVER ONLY, read at each request. Nothing unless `SAMPLE_CALLS=1` (off by default: the owner approves the audio first), a `sample-audio/manifest.json` (the site's version 1 with
 * a `samples` list, as scripts/site-samples-bake.mjs expects) whose entries are right, are `approved: true` AND whose sound file is there. A file marked `approved: false` (or without the mark) is never drawn; flipping a
 * mark is a manifest change and a rebuild. The audio and the manifest are NOT in the repository (sample-audio is git-ignored: the repository is public). They are not under public/ either: no file has an address; the
 * page gets a sound only through /listen/{id} (lib/site/sample-audio.ts).
 */
const rec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

export function parseLandingManifest(json: unknown, exists: (file: string) => boolean): LandingSample[] {
  if (!rec(json) || json.version !== 1 || !Array.isArray(json.samples)) return [];
  const out: LandingSample[] = [];
  for (const v of json.samples.slice(0, 80)) {
    if (!rec(v) || v.approved !== true) continue;
    const file = typeof v.file === "string" && /^[a-z0-9-]{1,60}\.mp3$/.test(v.file) ? v.file : null;
    const language = (LANDING_LANGS as readonly unknown[]).includes(v.language) ? (v.language as LandingLang) : null;
    const kind = isLandingKind(v.kind) ? v.kind : null;
    const slot = typeof v.slot === "number" && Number.isInteger(v.slot) && v.slot >= 1 && v.slot <= 20 ? v.slot : null;
    const seconds = typeof v.seconds === "number" && Number.isFinite(v.seconds) && v.seconds > 0 && v.seconds <= 600 ? v.seconds : null;
    const assistant = typeof v.assistant === "string" && v.assistant.trim() !== "" && v.assistant.length <= 30 ? v.assistant.trim() : null;
    if (!file || !language || !kind || !slot || !seconds || !exists(file)) continue;
    const id = file.replace(/\.mp3$/, "");
    if (out.some((x) => x.id === id)) continue;
    const { type, what } = landingWords(kind, language);
    out.push({ id, language, kind, slot, seconds, outbound: v.direction === "outgoing", assistant, type, what });
  }
  return out.sort((a, b) => a.slot - b.slot);
}

export function landingSamples(flag: string | undefined = process.env.SAMPLE_CALLS, dir: string = SAMPLE_AUDIO_DIR()): LandingSample[] {
  if (flag !== "1") return [];
  try {
    const json: unknown = JSON.parse(fs.readFileSync(path.join(dir, "manifest.json"), "utf8"));
    return parseLandingManifest(json, (file) => fs.existsSync(path.join(dir, file)));
  } catch {
    return [];
  }
}
