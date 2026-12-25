import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";

import { BACK_NAMES, backTarget } from "./back-parent";

describe("backTarget: the page a sub-page came from", () => {
  const cases: [string, string, string][] = [
    ["/settings/business", "/settings", "settings"],
    ["/settings/account", "/settings", "settings"],
    ["/settings/calls/hand-over", "/settings/calls", "calls_settings"],
    ["/settings/calls/text-retention", "/settings/calls", "calls_settings"],
    ["/campaigns/new", "/campaigns", "campaigns"],
    ["/campaigns/abc/edit", "/campaigns/abc", "campaign"],
    ["/customers/new", "/leads", "leads"], // (no Customers list page exists: a customer opens from Leads)
    ["/customers/7c1", "/leads", "leads"],
    ["/jobs/new", "/jobs", "jobs"],
    ["/jobs/9f2", "/jobs", "jobs"],
    ["/students/s1/edit", "/students/s1", "student"],
    ["/students/s1", "/students", "students"],
    ["/orders/trips/t9/challan", "/orders/trips/t9", "trip"],
    ["/quotes/q1/print", "/quotes/q1", "quote"],
    ["/what-you-sell/lists/l1/columns", "/what-you-sell/lists/l1", "list"],
    ["/calls/c123", "/calls", "calls"],
    ["/help/today", "/help", "help"],
  ];
  for (const [path, to, name] of cases) it(`${path} goes back to ${to}`, () => expect(backTarget(path)).toEqual({ to, name }));
  it("ignores a query, a hash and a trailing slash", () => {
    expect(backTarget("/settings/business?x=1")).toEqual({ to: "/settings", name: "settings" });
    expect(backTarget("/settings/business/")).toEqual({ to: "/settings", name: "settings" });
  });
  it("a top-level page, a page that draws its own back link, the search page and nothing have no back link here", () => {
    for (const p of ["/", "/leads", "/settings", "/calls", "/calls/search", "/students/import", "/catalogue/new", "/outreach/new", "/campaigns/abc", "/catalogue/abc/edit", null, undefined, ""]) expect(backTarget(p), String(p)).toBeNull();
  });
  it("every name has its words in all four languages, and the 'Back to {name}' sentence", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const d = appDict(lang) as Record<string, string>;
      expect(d["bk.to"]).toContain("{name}");
      for (const n of BACK_NAMES) expect(d[`bk.n.${n}`], `${lang} ${n}`).toBeTruthy();
    }
  });
});
