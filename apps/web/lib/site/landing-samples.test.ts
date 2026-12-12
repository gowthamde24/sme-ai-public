// @vitest-environment node
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { convert, KINDS, siteEntry } from "../../scripts/landing-samples-build.mjs";
import { landingSamples, parseLandingManifest } from "./landing-samples";
import landingData from "./landing-samples-data.json";
import { LANDING_LANGS, landingWords, clockOf } from "./landing-samples-types";

const entry = (over: Record<string, unknown> = {}) => ({ id: "saree-te", file: "saree-te.mp3", language: "te", kind: "saree", slot: 1, seconds: 79.1, direction: "incoming", assistant: "Bhavani", approved: true, ...over });
const all = () => true;

describe("the landing page's sample cards read the manifest", () => {
  it("draws an approved entry with its own-language words, and never one that is not approved or has no mark", () => {
    const got = parseLandingManifest({ version: 1, samples: [entry(), entry({ id: "x", file: "clinic-te.mp3", kind: "clinic", slot: 2, approved: false }), entry({ file: "dental-te.mp3", kind: "dental", slot: 3, approved: undefined })] }, all);
    expect(got.map((s) => s.id)).toEqual(["saree-te"]);
    expect(got[0]).toMatchObject({ language: "te", type: landingData.saree.type.te, what: landingData.saree.what.te, outbound: false }); // the label in the sample's language too (12 Dec 2026)
    expect(Object.keys(got[0])).not.toContain("assistant"); // the voice's name never reaches the public page (owner, 11 Dec 2026)
    expect(JSON.stringify(got)).not.toMatch(/\.mp3|\/samples\//); // the page is told no file name and no address
  });
  it("leaves out an entry whose file is missing, whose name is not a plain mp3 name, whose language or kind is unknown, or that repeats", () => {
    const bad = [entry({ file: "../x.mp3" }), entry({ language: "ta" }), entry({ kind: "nothing" }), entry({ seconds: 0 }), entry({ slot: 0 })];
    expect(parseLandingManifest({ version: 1, samples: bad }, all)).toEqual([]);
    expect(parseLandingManifest({ version: 1, samples: [entry()] }, () => false)).toEqual([]);
    expect(parseLandingManifest({ version: 1, samples: [entry(), entry()] }, all)).toHaveLength(1);
    expect(parseLandingManifest({ version: 2, samples: [entry()] }, all)).toEqual([]);
    expect(parseLandingManifest(null, all)).toEqual([]);
  });
  it("orders by slot and marks an outgoing call", () => {
    const got = parseLandingManifest({ version: 1, samples: [entry({ file: "car-te.mp3", kind: "car", slot: 8, direction: "outgoing" }), entry()] }, all);
    expect(got.map((s) => [s.slot, s.outbound])).toEqual([[1, false], [8, true]]);
  });
  it("is off unless SAMPLE_CALLS=1, and nothing when there is no manifest", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "landing-"));
    fs.writeFileSync(path.join(dir, "manifest.json"), JSON.stringify({ version: 1, samples: [entry()] }));
    fs.writeFileSync(path.join(dir, "saree-te.mp3"), "x");
    expect(landingSamples(undefined, dir)).toEqual([]);
    expect(landingSamples("1", path.join(dir, "none"))).toEqual([]);
    expect(landingSamples("1", dir)).toHaveLength(1);
  });
  it("has a business label and a one-line story in every language for every kind, none too long for a small card", () => {
    expect(Object.keys(landingData)).toEqual(KINDS);
    for (const kind of KINDS) for (const lang of LANDING_LANGS) {
      const w = landingWords(kind as keyof typeof landingData, lang);
      expect(w.type.length, `${kind}:${lang}`).toBeGreaterThan(2);
      expect(w.what.length, `${kind}:${lang}`).toBeLessThanOrEqual(80);
    }
  });
  it("shows a length as m:ss", () => {
    expect(clockOf(70.4)).toBe("1:10");
    expect(clockOf(59.9)).toBe("0:59");
  });
});

describe("the build script that prepares the cards' files", () => {
  const review = (over: Record<string, unknown> = {}) => ({ file: "01-saree-ff-telugu.mp3", language: "te", slot: 1, direction: "inbound", approved: true, voices: { assistant: { name: "Bhavani" } }, audiostat: { dur: 79.14 }, ...over });
  it("keeps only approved entries, names the file by kind and language, and never carries a private word", () => {
    const r = convert({ files: [review(), review({ file: "02-clinic-fm-telugu.mp3", slot: 2, approved: false })] }, {});
    expect(r.manifest.samples).toEqual([{ id: "saree-te", file: "saree-te.mp3", language: "te", kind: "saree", slot: 1, seconds: 79.1, direction: "incoming", assistant: "Bhavani", approved: true }]);
    expect(r.files).toEqual([["01-saree-ff-telugu.mp3", "saree-te.mp3"]]);
    expect(JSON.stringify(r.manifest)).not.toMatch(/transcript|combination|voices|stack19/i);
  });
  it("keeps the others with --all (a preview), still marked not approved", () => {
    expect(siteEntry(review({ approved: false }), { all: true }).entry?.approved).toBe(false);
    expect(siteEntry(review({ approved: false }), {}).skip).toBe("not approved");
  });
  it("leaves out an entry with no slot, language or length", () => {
    expect(siteEntry(review({ slot: 11 }), {}).skip).toBeTruthy();
    expect(siteEntry(review({ language: "ta" }), {}).skip).toBeTruthy();
    expect(siteEntry(review({ audiostat: {} }), {}).skip).toBeTruthy();
  });
});
