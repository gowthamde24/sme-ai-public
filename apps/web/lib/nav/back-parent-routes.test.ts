import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { NAV, MENU_V6 } from "@/components/v2/app/nav";

import { BACK_TABLE, backTarget } from "./back-parent";

/** Every page of a workspace, from the app folder itself: "/leads", "/settings/account", "/campaigns/[campaignId]/edit" ... ([x] = a part that changes). */
const ROOT = path.join(import.meta.dirname, "../../app/app/tenants/[tenantId]");
const walk = (dir: string, prefix: string): string[] =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    if (!e.isDirectory()) return e.name === "page.tsx" ? [prefix || "/"] : [];
    if (e.name.startsWith("(") || e.name.startsWith("_") || e.name.startsWith("@")) return walk(path.join(dir, e.name), prefix);
    return walk(path.join(dir, e.name), `${prefix}/${e.name}`);
  });
const ROUTES = walk(ROOT, "");
const asRegex = (route: string) => new RegExp(`^${route.split("/").map((s) => (/^\[.+\]$/.test(s) ? "[^/]+" : s.replace(/[.*+?^${}()|\\]/g, "\\$&"))).join("/")}$`);
const exists = (p: string) => ROUTES.some((r) => asRegex(r).test(p === "" ? "/" : p));
const sample = (route: string) => route.replace(/\[[^\]]+\]/g, "x1");

describe("the back-link table against the real pages of a workspace (owner bug, 5 Dec 2026)", () => {
  it("finds the pages (the walk itself works)", () => {
    expect(ROUTES.length).toBeGreaterThan(60);
    expect(ROUTES).toContain("/leads");
    expect(ROUTES).toContain("/settings/account");
  });
  it("a page one level deep (a top-level page) NEVER has a back link", () => {
    for (const r of ROUTES.filter((x) => x.split("/").filter(Boolean).length <= 1)) expect(backTarget(sample(r)), r).toBeNull();
    expect(backTarget("/")).toBeNull();
    expect(backTarget("")).toBeNull();
  });
  it("every row of the side menu (and every page in the nav table) is a top-level destination: no back link on any of them", () => {
    const rows = [...NAV, ...MENU_V6.flatMap((g) => g.rows)];
    for (const r of rows) {
      const p = "path" in r ? (r as { path?: string }).path : undefined;
      if (typeof p === "string" && p !== "") expect(backTarget(p.split("?")[0]), `${(r as { id: string }).id} ${p}`).toBeNull();
    }
    for (const top of ["/", "/ai-team", "/my-assistant", "/leads", "/chats", "/performance", "/calls", "/campaigns", "/instant-leads", "/what-you-sell", "/connectors", "/phone-number", "/usage", "/billing", "/settings", "/developers", "/lead-sources", "/integrations"]) expect(backTarget(top), top).toBeNull();
  });
  it("a back link exists only for a page two or more levels deep, and its parent is a REAL page of the workspace", () => {
    const withLink = ROUTES.filter((r) => backTarget(sample(r)) !== null);
    expect(withLink.length).toBeGreaterThan(15);
    const problems: string[] = [];
    for (const r of withLink) {
      const s = sample(r);
      const t = backTarget(s)!;
      if (r.split("/").filter(Boolean).length < 2) problems.push(`${r} is a top-level page and must have no back link`);
      if (!exists(t.to.replace("x1", "x1"))) problems.push(`${r}: its parent ${t.to} is not a page`);
      if (t.to === s) problems.push(`${r} points at itself`);
    }
    expect(problems).toEqual([]);
  });
  it("every row of the table matches at least one real page (no row for a page that does not exist)", () => {
    for (const [re] of BACK_TABLE) expect(ROUTES.some((r) => re.test(sample(r))), String(re)).toBe(true);
  });
  it("the pages the owner named: team members and 'Waiting for you or paused' go back to their real parent", () => {
    expect(backTarget("/ai-team/training")).toEqual({ to: "/ai-team", name: "jobs" });
    expect(backTarget("/jobs/new")).toEqual({ to: "/jobs", name: "jobs" });
    expect(backTarget("/jobs/some-job")).toEqual({ to: "/jobs", name: "jobs" });
    expect(backTarget("/employees/new")).toEqual({ to: "/employees", name: "employees" });
    expect(backTarget("/ai-team")).toBeNull();
    expect(backTarget("/employees")).toBeNull();
    expect(backTarget("/jobs")).toBeNull();
  });
});
