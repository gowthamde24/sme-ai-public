import { describe, expect, it } from "vitest";

import { parseSampleManifest } from "./sample-calls";
import * as script from "../../scripts/site-samples.mjs";
import { SAMPLE_TYPE_WORDS } from "./sample-calls-types";

// the plain script is typed loosely here: its answers are { entry } or { skip } and the tests read both
type Out = { entry?: Record<string, any>; skip?: string; source?: unknown }; // eslint-disable-line @typescript-eslint/no-explicit-any
const convertSample = script.convertSample as unknown as (s: unknown, o?: Record<string, unknown>) => Out;
const convertManifest = script.convertManifest as unknown as (j: unknown, o?: Record<string, unknown>) => any; // eslint-disable-line @typescript-eslint/no-explicit-any
const TYPE_OF = script.TYPE_OF as Record<string, string>;

const sample = (over: Record<string, unknown> = {}) => ({
  id: "clinic-appointment-te", title: "Clinic: booking an appointment", business_type: "clinic", language: "te", direction: "incoming",
  voices: { assistant: { name: "Kavitha", voice_code: "te-kavitha", engine: "x" }, customer: { name: "Divya", voice_code: "te-divya", engine: "y" } },
  audio: { real: { file: "~/x/real.mp3", seconds: 60.1 }, fast: { file: "~/x/fast.mp3", seconds: 56.8 } }, recommended_for_site: "real",
  transcript: [{ who: "assistant", text: "a", start_s: 0.5, end_s: 4 }, { who: "customer", text: "b", start_s: 5, end_s: 8 }],
  depends_on_caller_number_fix: false, do_not_publish_until_lifted_per_file_by_planner: false, ...over,
});

describe("the script that prepares the website's samples from C1's manifest", () => {
  it("makes the site's own entry: the recommended audio, direction, type word, the two voices' names, no engine names", () => {
    const { entry, source } = convertSample(sample());
    expect(entry).toMatchObject({ id: "clinic-appointment-te", direction: "incoming", business_type: "clinic", seconds: 60.1, file: "clinic-appointment-te.mp3", title: { en: "Clinic: booking an appointment" }, voices: [{ role: "assistant", name: "Kavitha" }, { role: "customer", name: "Divya" }] });
    expect(source).toBe("~/x/real.mp3");
    expect(JSON.stringify(entry)).not.toMatch(/Sarvam|Cartesia|bulbul|sonic|engine/i); // no vendor names reach the page
    expect(convertSample(sample({ recommended_for_site: "fast" })).source).toBe("~/x/fast.mp3");
  });
  it("leaves out what the planner has not lifted, and what needs the caller-number fix unless it is live; never half an entry", () => {
    expect(convertSample(sample({ do_not_publish_until_lifted_per_file_by_planner: true })).skip).toMatch(/planner/);
    expect(convertSample(sample({ depends_on_caller_number_fix: true })).skip).toMatch(/caller-number/);
    expect(convertSample(sample({ depends_on_caller_number_fix: true }), { withCallerNumber: true }).entry).toBeTruthy();
    for (const over of [{ id: "A B" }, { direction: "sideways" }, { language: "fr" }, { transcript: [] }, { audio: {} }]) expect(convertSample(sample(over)).skip, JSON.stringify(over)).toBeTruthy();
  });
  it("every business word it maps to is a type the website has a word for; an unknown word gives no label, the sample stays", () => {
    for (const id of Object.values(TYPE_OF)) expect(Object.hasOwn(SAMPLE_TYPE_WORDS, id as string), String(id)).toBe(true);
    expect(convertSample(sample({ business_type: "recruitment" })).entry?.business_type).toBeUndefined();
  });
  it("what it writes is what the page reads", () => {
    const { manifest, files } = convertManifest({ samples: [sample(), sample({ id: "out-te", direction: "outgoing" }), sample({ id: "held", do_not_publish_until_lifted_per_file_by_planner: true })] });
    expect(files.map((f: string[]) => f[1])).toEqual(["clinic-appointment-te.mp3", "out-te.mp3"]);
    const read = parseSampleManifest(manifest, () => true);
    expect(read.map((e) => [e.id, e.direction, e.type, e.voices.assistant])).toEqual([["clinic-appointment-te", "incoming", "clinic", "Kavitha"], ["out-te", "outgoing", "clinic", "Kavitha"]]);
  });

  it("a voice is marked tuned ONLY when its id is one of the ten that have a tuned preset (lib/site/tuned-voices.json); no other voice, and no voice without an id", () => {
    const entry = convertSample(sample({ voices: { assistant: { name: "Shalini", voice_code: "en-shalini" }, customer: { name: "Divya", voice_code: "te-divya" } } })).entry;
    expect(entry?.voices).toEqual([{ role: "assistant", name: "Shalini", tuned: false }, { role: "customer", name: "Divya", tuned: true }]);
    const none = convertSample(sample({ voices: { assistant: { name: "A" }, customer: { name: "B", voice_code: "te-divya_call1" } } })).entry;
    expect(none?.voices.map((v: { tuned: boolean }) => v.tuned)).toEqual([false, false]);
  });
  it("every sample marked do_not_publish_until_lifted_per_file_by_planner stays out (the planner lifts the mark file by file)", () => {
    expect(convertSample(sample({ do_not_publish_until_lifted_per_file_by_planner: true })).skip).toBe("not lifted by the planner");
    expect(convertSample(sample({ do_not_publish_until_lifted_per_file_by_planner: false })).entry).toBeTruthy();
  });

});

describe("C1's manifest of 3 Dec 2026 (version 2, one file per sample)", () => {
  const flat = (over: Record<string, unknown> = {}) => ({
    id: "salon-hi-b1", card: "salon", language: "hi", title: "unisex salon (Glow Touch Salon, invented)", file: "salon-hi-b1.mp3", seconds: 58.2, direction: "incoming", business_type: "unisex salon (Glow Touch Salon, invented)",
    voices: [{ role: "assistant", name: "Asha", gender: "woman", engine: "Cartesia" }, { role: "customer", name: "Rohit", gender: "man", engine: "Cartesia" }], tuned: { assistant: false }, depends_on: ["none"], product_support: "live", draft: "draft", do_not_publish: false, publish_ready: true,
    transcript: [{ who: "assistant", text: "नमस्ते", start_s: 0.5, end_s: 3 }, { who: "customer", text: "हाँ", start_s: 3.5, end_s: 5 }], ...over,
  });
  it("makes the site's entry: our file name, a title without the made-up business name, the card's business type, the voices' names, product_support", () => {
    const { entry, source } = convertSample(flat(), { audioOf: (f: string) => `/private/${f}` });
    expect(entry).toMatchObject({ id: "salon-hi-b1", language: "hi", direction: "incoming", title: { en: "Unisex salon" }, file: "salon-hi-b1.mp3", seconds: 58.2, business_type: "general_business", product_support: "live" });
    expect(entry?.voices).toEqual([{ role: "assistant", name: "Asha", tuned: false }, { role: "customer", name: "Rohit", tuned: false }]);
    expect(source).toBe("/private/salon-hi-b1.mp3");
    expect(JSON.stringify(entry)).not.toMatch(/Glow Touch|invented/);
  });
  it("leaves out what is not ready: do_not_publish true, publish_ready false (with C1's reason), and every outgoing call unless --with-outgoing", () => {
    expect(convertSample(flat({ do_not_publish: true })).skip).toBe("do_not_publish is still true");
    expect(convertSample(flat({ publish_ready: false, blocked_by: "caller_number" })).skip).toBe("not ready: caller_number");
    expect(convertSample(flat({ direction: "outgoing" })).skip).toBe("outgoing calls are not published yet");
    expect(convertSample(flat({ direction: "outgoing" }), { withOutgoing: true }).entry?.direction).toBe("outgoing");
    expect(convertSample(flat({ publish_ready: undefined, depends_on: ["caller_number"] })).skip).toBe("depends on the caller-number fix");
  });
  it("a voice is tuned only when C1's `tuned` says so for its role; coming_soon is kept for ta, ml and mr", () => {
    const t = convertSample(flat({ tuned: { assistant: true, customer: true } })).entry;
    expect(t?.voices.map((v: { tuned: boolean }) => v.tuned)).toEqual([true, true]);
    expect(convertSample(flat({ language: "ml", product_support: "coming_soon" })).entry?.product_support).toBe("coming_soon");
  });
  it("what it writes is what the page reads: Malayalam and Marathi are accepted languages and come out coming soon", () => {
    const { manifest, files, skipped } = convertManifest({ samples: [flat(), flat({ id: "salon-ml-a", language: "ml", product_support: "coming_soon" }), flat({ id: "old-te", language: "te", publish_ready: false, blocked_by: "caller_number" })] }, { audioOf: (f: string) => f });
    expect(files.map((f: string[]) => f[1])).toEqual(["salon-hi-b1.mp3", "salon-ml-a.mp3"]);
    expect(skipped).toEqual([["old-te", "not ready: caller_number"]]);
    const read = parseSampleManifest(manifest, () => true);
    expect(read.map((e) => [e.id, e.language, e.support])).toEqual([["salon-hi-b1", "hi", "live"], ["salon-ml-a", "ml", "coming_soon"]]);
  });
});
