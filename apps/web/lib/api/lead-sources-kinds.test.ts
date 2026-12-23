import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { LISTED_KINDS, LISTED_TAGS, SOURCE_STATUSES } from "@/lib/lead-desk/sources/types";

import { parseSources } from "./lead-sources";
import { skippedRows } from "./shape";

const MODELS = readFileSync(resolve(__dirname, "../../../../services/ai-api/app/lead_sources/models.py"), "utf8");
const literal = (name: string): string[] => [...(new RegExp(`^${name} = Literal\\[([^\\]]*)\\]`, "m").exec(MODELS)?.[1] ?? "").matchAll(/"([^"]+)"/g)].map((m) => m[1]);

const row = (kind: string, tag: string) => ({ id: "22222222-2222-4222-8222-222222222222", kind, tag, label: "x", status: "active", created_at: "2026-12-01T00:00:00Z", last_received_at: null, received_count: 0, token_hint: null, cost_per_lead_paise: null, consent_confirmed: true, available: true });

describe("the lead sources the API can answer with", () => {
  it("are all read by the web", () => {
    expect([...LISTED_KINDS].sort()).toEqual(literal("SourceKind").sort());
    expect([...LISTED_TAGS].sort()).toEqual(literal("SourceTag").sort());
  });
  it("a missed-calls and a Google Ads source are listed", () => {
    expect(parseSources({ items: [row("missed_calls", "missed_calls"), row("google_ads", "google_ads"), row("webhook", "lead_finder")] }).map((s) => s.kind)).toEqual(["missed_calls", "google_ads", "webhook"]);
  });
  it("a disconnected source is read as disconnected, beside the others", () => {
    expect(MODELS).toContain(`status: Literal[${SOURCE_STATUSES.map((s) => `"${s}"`).join(", ")}]`);
    expect(parseSources({ items: [row("website_form", "website_form"), { ...row("indiamart", "indiamart"), status: "disconnected" }] }).map((s) => s.status)).toEqual(["active", "disconnected"]);
  });
  it("a status newer than this web is not known, never active; a row that cannot be read is left out and counted", () => {
    const list = parseSources({ items: [{ ...row("website_form", "website_form"), status: "suspended" }, { ...row("indiamart", "indiamart"), id: "x" }, row("webhook", "webhook")] });
    expect(list.map((s) => s.status)).toEqual(["unknown", "active"]);
    expect(skippedRows(list)).toBe(1);
  });
  it("one newer than this web is left out, and the others are still read", () => {
    expect(parseSources({ items: [row("fax", "fax"), row("website_form", "website_form")] }).map((s) => s.kind)).toEqual(["website_form"]);
  });
});
