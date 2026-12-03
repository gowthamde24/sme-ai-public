import fs from "node:fs";
import path from "node:path";

import { isSampleCard, isSampleType, SAMPLE_LANGS, supportOf, type SampleCallLang, type SampleEntry, type SampleLine, type SampleVoices } from "./sample-calls-types";

/**
 * Which sample calls the home page shows. SERVER ONLY, read at each request. Nothing unless `SAMPLE_CALLS=1` (off by default: publishing waits for the voice providers' publish-terms check and the owner's release yes), and then only the entries of
 * `public/samples/manifest.json` that are right AND whose sound file is there. No manifest, an unreadable one or no good entry = no section: that is normal. The audio and the manifest are NOT in the repository (public/samples/.gitignore): the
 * repository is public and anything under public/ is served to anybody, whatever this switch says.
 */
const rec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const text = (v: unknown, max: number): string | null => (typeof v === "string" && v.trim() !== "" && v.length <= max ? v.trim() : null);
const seconds = (v: unknown, max: number): number | null => (typeof v === "number" && Number.isFinite(v) && v >= 0 && v <= max ? v : null);

function readLine(v: unknown, length: number): SampleLine | null {
  if (!rec(v)) return null;
  const who = v.who === "assistant" || v.who === "customer" ? v.who : null;
  const start = seconds(v.start_s, length + 1);
  const end = seconds(v.end_s, length + 1);
  const words = text(v.text, 500);
  return who && start !== null && end !== null && end > start && words ? { who, start, end, text: words } : null;
}

/** The two voices' names: short text, each optional. A voice without a name is not named on the card. */
function readVoices(v: unknown): SampleVoices {
  const names: SampleVoices = { assistant: null, customer: null, tuned: { assistant: false, customer: false } };
  if (!Array.isArray(v)) return names;
  for (const x of v.slice(0, 4)) {
    if (!rec(x)) continue;
    const name = text(x.name, 30);
    if (name && (x.role === "assistant" || x.role === "customer") && names[x.role] === null) {
      names[x.role] = name;
      names.tuned[x.role] = x.tuned === true;
    }
  }
  return names;
}

function readSample(v: unknown, exists: (file: string) => boolean): SampleEntry | null {
  if (!rec(v)) return null;
  const id = typeof v.id === "string" && /^[a-z0-9-]{1,60}$/.test(v.id) ? v.id : null;
  const file = typeof v.file === "string" && /^[a-z0-9-]{1,60}\.mp3$/.test(v.file) ? v.file : null;
  const language = (SAMPLE_LANGS as readonly unknown[]).includes(v.language) ? (v.language as SampleCallLang) : null;
  const length = seconds(v.seconds, 600);
  const title: Partial<Record<string, string>> = {};
  if (rec(v.title)) for (const l of SAMPLE_LANGS) {
    const t = text(v.title[l], 90);
    if (t) title[l] = t;
  }
  const card = isSampleCard(v.card) ? v.card : null;
  if (!id || !file || !language || !length || (!title.en && !card) || !Array.isArray(v.transcript) || v.transcript.length === 0 || v.transcript.length > 200) return null;
  const lines = v.transcript.map((l) => readLine(l, length));
  if (lines.some((l) => l === null) || !exists(file)) return null; // a transcript with a bad line is not shown half
  // no `direction` = incoming (version 1 of the manifest); any other word is an entry we cannot place, never guessed as incoming
  const direction = v.direction === undefined || v.direction === "incoming" ? "incoming" : v.direction === "outgoing" ? "outgoing" : null;
  if (!direction) return null;
  const type = isSampleType(v.business_type) ? v.business_type : null;
  return { id, language, support: supportOf(language, v.product_support), card, title, src: `/samples/${file}`, seconds: length, lines: (lines as SampleLine[]).sort((a, b) => a.start - b.start), direction, type, voices: readVoices(v.voices) };
}

/** The most samples the page reads from the manifest (the 3 Dec release has 55). */
export const MAX_SAMPLES = 80;

export function parseSampleManifest(json: unknown, exists: (file: string) => boolean): SampleEntry[] {
  if (!rec(json) || json.version !== 1 || !Array.isArray(json.samples)) return [];
  const out: SampleEntry[] = [];
  // the release holds 55 conversations (3 Dec 2026): the cap is a safety limit against a runaway file, not a selection
  for (const entry of json.samples.slice(0, MAX_SAMPLES)) {
    const sample = readSample(entry, exists);
    if (sample && !out.some((x) => x.id === sample.id)) out.push(sample);
  }
  return out;
}

export function sampleCalls(flag: string | undefined = process.env.SAMPLE_CALLS, dir: string = path.join(process.cwd(), "public", "samples")): SampleEntry[] {
  if (flag !== "1") return [];
  try {
    const json: unknown = JSON.parse(fs.readFileSync(path.join(dir, "manifest.json"), "utf8"));
    return parseSampleManifest(json, (file) => fs.existsSync(path.join(dir, file)));
  } catch {
    return [];
  }
}
