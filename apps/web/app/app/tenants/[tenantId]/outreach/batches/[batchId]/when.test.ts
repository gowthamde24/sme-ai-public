import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";

const PAGE = readFileSync(resolve(__dirname, "page.tsx"), "utf8");

describe("a call plan's When line", () => {
  it("names the days only when both are known; else the calling hours", () => {
    expect(PAGE).toContain("plan.windowFrom && plan.windowTo ?");
    expect(PAGE).toContain('words["ol.when.hours"]');
    for (const lang of ["en", "te", "hi", "kn"] as const) expect((appDict(lang) as Record<string, string>)["ol.when.hours"], lang).toBeTruthy();
  });
});
