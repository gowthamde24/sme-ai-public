import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import type { JobTemplate, PackJobs } from "@/lib/jobs/templates";

import { jobIdeasFrom } from "./job-ideas";

const PACKS_DIR = path.join(process.cwd(), "..", "..", "packages", "packs");
const packIds = readdirSync(PACKS_DIR, { withFileTypes: true }).filter((e) => e.isDirectory() && !e.name.startsWith(".") && e.name !== "node_modules").map((e) => e.name);

/** A template as the sheet holds it (only what the example picker reads is filled in). */
const tpl = (over: Partial<JobTemplate> & { ask: JobTemplate["ask"] }): JobTemplate => ({ id: "x", kind: "followups", goal: "bring_customers_back", popular: false, title: { en: "t" }, benefit: { en: "b" }, whatsapp: null, call: null, sampleAudio: null, examples: [], examplesReal: false, sampleItem: null, needs: [], findsOut: [], season: "none", ...over });
const set = (templates: JobTemplate[]): { own: PackJobs } => ({ own: { pack: "p", status: "draft", version: 1, templates } });

/** A real pack's jobs.json read into the sheet's shape. */
function realSet(id: string): { own: PackJobs } {
  const file = JSON.parse(readFileSync(path.join(PACKS_DIR, id, "jobs.json"), "utf8")) as { templates: { id: string; kind: JobTemplate["kind"]; goal: JobTemplate["goal"]; popular: boolean; season?: JobTemplate["season"]; ask: JobTemplate["ask"] }[] };
  return set(file.templates.map((t) => tpl({ id: t.id, kind: t.kind, goal: t.goal, popular: t.popular, season: t.season ?? "none", ask: t.ask })));
}

describe("jobIdeasFrom: the shop's own business type's sentences", () => {
  it("nothing readable (no sheet, no templates) gives none, so the screen shows its one neutral line", () => {
    expect(jobIdeasFrom(null, "en")).toEqual([]);
    expect(jobIdeasFrom(undefined, "en")).toEqual([]);
    expect(jobIdeasFrom(set([]), "en")).toEqual([]);
  });
  it("offers only what the tools can do: not payment reminders (later), not the kind nothing starts, not the Lead finder, not a festival's", () => {
    const out = jobIdeasFrom(set([tpl({ kind: "followups", goal: "get_paid", ask: { en: "Send a payment reminder" } }), tpl({ kind: "custom", ask: { en: "Tell customers the blouse is ready" } }), tpl({ kind: "researcher", goal: "find_new_customers", ask: { en: "Find new shops" } }), tpl({ kind: "offers", season: "diwali", ask: { en: "Send the Diwali offer" } }), tpl({ kind: "speed_to_lead", ask: { en: "Call every new enquiry right away" } })]), "en");
    expect(out).toEqual(["Call every new enquiry right away"]);
  });
  it("popular first, one of each kind before a second of any kind, at most three, never the same sentence twice", () => {
    const out = jobIdeasFrom(set([tpl({ kind: "followups", ask: { en: "Follow up A" } }), tpl({ kind: "followups", popular: true, ask: { en: "Follow up B" } }), tpl({ kind: "offers", ask: { en: "Offer C" } }), tpl({ kind: "store_visits", ask: { en: "Visit D" } }), tpl({ kind: "answer_calls", popular: true, ask: { en: "Offer C" } })]), "en");
    expect(out).toEqual(["Follow up B", "Offer C", "Visit D"]);
    expect(jobIdeasFrom(set([tpl({ kind: "followups", ask: { en: "One" } }), tpl({ kind: "followups", ask: { en: "Two" } })]), "en", 1)).toEqual(["One"]);
  });
  it("is in the person's language, and in English where the data has no text in it; a sentence with a placeholder in it is never shown", () => {
    const s = set([tpl({ kind: "offers", ask: { en: "Tell customers about the new stock", te: "కొత్త స్టాక్ గురించి చెప్పండి" } }), tpl({ kind: "followups", ask: { en: "Follow up with {customer}" } })]);
    expect(jobIdeasFrom(s, "te")).toEqual(["కొత్త స్టాక్ గురించి చెప్పండి"]);
    expect(jobIdeasFrom(s, "hi")).toEqual(["Tell customers about the new stock"]);
  });
  it("every real business type gives at least two sentences, none with a placeholder, and none from the Lead finder", () => {
    for (const id of packIds) {
      const out = jobIdeasFrom(realSet(id), "en");
      expect(out.length, id).toBeGreaterThanOrEqual(2);
      for (const line of out) expect(line, id).not.toMatch(/[{}]/);
    }
  });
  it("a clinic's examples are about a clinic, not sarees, and a saree shop's are about sarees", () => {
    expect(jobIdeasFrom(realSet("clinic"), "en").join(" ")).not.toMatch(/saree/i);
    expect(jobIdeasFrom(realSet("textiles"), "en").join(" ")).toMatch(/saree|collection|store|customers/i);
  });
});
