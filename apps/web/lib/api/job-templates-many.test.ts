import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { parseNewJobSheet } from "./job-templates";

const PACKS = path.resolve(import.meta.dirname, "../../../../packages/packs");

describe("the ideas with EVERY business type of the repository (21 Dec 2026: more than 20 types and no idea was drawn at all)", () => {
  it("GET /jobs/templates for a saree shop: its own ideas and all the other types' are read", () => {
    const files = readdirSync(PACKS).flatMap((pack) => {
      try {
        return [{ pack, jobs: JSON.parse(readFileSync(path.join(PACKS, pack, "jobs.json"), "utf8")) as unknown }];
      } catch {
        return [];
      }
    });
    const own = files.find((f) => f.pack === "textiles")!;
    const others = files.filter((f) => f.pack !== "textiles").map((f) => ({ pack: f.pack, name: { en: f.pack }, jobs: f.jobs }));
    expect(others.length).toBeGreaterThan(20);
    const sheet = parseNewJobSheet({ business_type: { pack: "textiles", name: { en: "Saree shop" } }, own: own.jobs, others }, true);
    expect(sheet.own.templates.length).toBeGreaterThan(0);
    expect(sheet.others).toHaveLength(others.length);
  });
});
