import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff", redirect: vi.fn() }));

import { FunnelView, HealthView, SignupsView, SupportNumbersView, UsageView } from "@/components/v2/app/staff/Analysis";

import { indiaDay, parseFunnel, parseHealth, parseSignups, parseSupportNumbers, parseUsage, periodOf, sampleFunnelJson, sampleHealthJson, sampleSignupsJson, sampleSupportNumbersJson, sampleUsageJson } from "./analysis";
import { ANALYSIS_ROLES, makeAnalysisSource } from "./analysis-source";
import { ANALYSIS } from "./analysis-words";
import { NAV, navOpen } from "./nav";

const now = new Date("2026-12-13T20:00:00Z"); // 01:30 on 14 Dec in India
const p = periodOf("7d", now);

describe("the analysis pages' data (work order item 3)", () => {
  it("periods are India dates, `to` inclusive", () => {
    expect(indiaDay(now)).toBe("2026-12-14");
    expect(p).toEqual({ from: "2026-12-08", to: "2026-12-14", key: "7d" });
    expect(periodOf("junk", now).key).toBe("30d");
  });

  it("reads the five answers, and refuses a broken one by naming the field, never the value", () => {
    expect(parseSignups(sampleSignupsJson(p, true)).days).toHaveLength(7);
    expect(parseFunnel(sampleFunnelJson(p)).totals.withTick).toBe(0);
    expect(parseUsage(sampleUsageJson(p)).perMinute?.ratePaise).toBe(500);
    expect(parseHealth(sampleHealthJson(now)).quiet).toHaveLength(1);
    expect(parseSupportNumbers(sampleSupportNumbersJson(p)).firstReply?.median).toBe(42);
    expect(() => parseSignups({ ...sampleSignupsJson(p, true), total: "lots" })).toThrow(/total/);
    expect(() => parseFunnel({ days: [{ day: "13/12/2026", signups: 1, signups_with_tick: 0 }], totals: { signups: 1, signups_with_tick: 0 } })).toThrow(/day/);
  });

  it("an older usage answer (no by_day, no per_minute) still reads", () => {
    const { by_day: _d, per_minute: _m, ...old } = sampleUsageJson(p);
    const u = parseUsage(old);
    expect(u.byDay).toBeNull();
    expect(u.perMinute).toBeNull();
  });

  it("never reads a phone number, an e-mail address or message words, even when the answer carries one", () => {
    const raw = sampleSignupsJson(p, true);
    const leaky = { ...raw, items: raw.items.map((r) => ({ ...r, phone: "+919999999999", email: "x@y.in", message: "hello" })) };
    const html = renderToStaticMarkup(<SignupsView data={parseSignups(leaky)} csvHref={null} />);
    expect(html).not.toContain("9999999999");
    expect(html).not.toContain("x@y.in");
  });
});

describe("who may read what (C1, 13 Dec 2026)", () => {
  it("the sample refuses what the API refuses", async () => {
    for (const role of ["owner", "support", "finance", "viewer"] as const) {
      const src = makeAnalysisSource("mock", "t", role, () => now);
      const got = { signups: await src.signups(p), funnel: await src.funnel(p), usage: await src.usage(p), health: await src.health(), support: await src.supportNumbers(p) };
      for (const [kind, r] of Object.entries(got)) expect(r.ok, `${role} ${kind}`).toBe(ANALYSIS_ROLES[kind as keyof typeof ANALYSIS_ROLES].includes(role));
      if (!got.signups.ok) expect(got.signups.failure).toBe("no_access");
    }
  });

  it("a viewer gets sign-up counts and no rows, and the menu shows a viewer Sign-ups and Funnel only", async () => {
    const got = await makeAnalysisSource("mock", "t", "viewer", () => now).signups(p);
    expect(got.ok && got.data.items.length === 0 && got.data.total > 0).toBe(true);
    expect(navOpen("usage", "viewer")).toBe(false);
    expect(navOpen("health", "viewer")).toBe(false);
    expect(navOpen("signups", "viewer")).toBe(true);
    expect(navOpen("businesses", "viewer")).toBe(false);
    expect(navOpen("support", "viewer")).toBe(false);
    expect(navOpen("money", "viewer")).toBe(false);
    expect(navOpen("signups", "support")).toBe(false);
    expect(navOpen("health", "support")).toBe(true);
    expect(navOpen("usage", "finance")).toBe(true);
  });

  it("the support page is called Support stats in the menu and its title, at the same address (16 Dec 2026)", () => {
    const item = NAV.find((n) => n.key === "support-numbers");
    expect(item?.label).toBe("Support stats");
    expect(item?.href).toBe("/staff/support-numbers");
    expect(ANALYSIS.titles.support).toBe("Support stats");
    expect(JSON.stringify(NAV)).not.toContain("Support numbers");
  });
});

describe("the pages' bodies", () => {
  it("draw the numbers in words a person can read, with a table behind every chart", () => {
    const s = renderToStaticMarkup(<SignupsView data={parseSignups(sampleSignupsJson(p, true))} csvHref="/staff/signups/csv?period=7d" />);
    expect(s).toContain("Show the numbers");
    expect(s).toContain('href="/staff/signups/csv?period=7d"');
    expect(s).toContain("No source is stored yet");
    // a reel's sign-up (SIGNUP_SOURCE, planner 14 Dec): its one-line source shows on its row
    const json = sampleSignupsJson(p, true) as { items: Record<string, unknown>[] };
    json.items[0] = { ...json.items[0], source: "ig / reel / diwali" };
    (json as Record<string, unknown>).by_source = [{ key: "ig / reel / diwali", count: 3 }];
    expect(renderToStaticMarkup(<SignupsView data={parseSignups(json)} csvHref={null} />)).toContain("ig / reel / diwali");
    const f = renderToStaticMarkup(<FunnelView data={parseFunnel(sampleFunnelJson(p))} />);
    expect(f).toContain("Nobody is followed");
    const u = renderToStaticMarkup(<UsageView data={parseUsage(sampleUsageJson(p))} totalsOnly />);
    expect(u).toContain("Margin per minute");
    expect(u).not.toContain('data-part="per-business"'); // a viewer: totals only
    const h = renderToStaticMarkup(<HealthView data={parseHealth(sampleHealthJson(now))} keep="" canOpen={false} />);
    expect(h).toContain("No failed payments.");
    expect(h).not.toContain("/staff/businesses?q="); // a viewer cannot open a business
    const n = renderToStaticMarkup(<SupportNumbersView data={parseSupportNumbers(sampleSupportNumbersJson(p))} />);
    expect(n).toContain("1 ticket<");
    expect(n).toContain("42 min");
  });
});
