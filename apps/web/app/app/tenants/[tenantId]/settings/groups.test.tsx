import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ role: "owner" }));
vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("notFound");
  },
  redirect: (to: string) => {
    throw new Error(`redirect:${to}`);
  },
}));
vi.mock("./group", async (orig) => {
  const real = await orig<typeof import("./group")>();
  const { wordsFor } = await import("@/i18n/app-words");
  return { ...real, groupContext: async (tenantId: string) => ({ lang: "en", role: h.role, admin: h.role === "owner" || h.role === "admin", base: `/app/tenants/${tenantId}`, words: wordsFor("en", ["sg."]) }) };
});

import AccountGroup from "./account/page";
import AssistantGroup from "./assistant/page";
import BusinessGroup from "./business/page";
import CallsGroup from "./calls/page";
import SettingsHome from "./page";

const T = "22222222-2222-4222-8222-222222222222";
const B = `/app/tenants/${T}`;
const props = (query: Record<string, string | string[]> = {}) => ({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve(query) }) as never;
const anchors = (html: string) => [...html.matchAll(/<a ([^>]*)>/g)].map((m) => ({ row: /data-row="([a-z_]+)"/.exec(m[1])?.[1], href: /href="([^"]+)"/.exec(m[1])?.[1] })).filter((x) => x.row);
const hrefs = (html: string) => anchors(html).map((x) => x.row);
const rowHrefs = (html: string) => Object.fromEntries(anchors(html).map((x) => [x.row, x.href]));
const draw = async (page: (p: never) => Promise<React.ReactElement>, query?: Record<string, string | string[]>) => renderToStaticMarkup(await page(props(query)));
beforeEach(() => {
  h.role = "owner";
  vi.stubEnv("APP_V4", "1");
  vi.stubEnv("JOBS", "1");
  vi.stubEnv("EMPLOYEES", "1");
});

describe("Settings: five plain rows", () => {
  it("the Owner sees the five groups, each opening its own page; Money is Billing", async () => {
    const html = await draw(SettingsHome as never);
    expect(rowHrefs(html)).toEqual({ business: `${B}/settings/business`, assistant: `${B}/settings/assistant`, calls: `${B}/settings/calls`, money: `${B}/billing`, account: `${B}/settings/account` });
    expect(html).toContain("Your business");
    expect(html).toContain("Account and safety");
    expect(html).toContain("Everything here already has a safe setting. You can leave it as it is.");
    expect(hrefs(html).length).toBe(5);
  });
  it("Sales and Viewers see only Your business and Account and safety (no assistant, calls or money)", async () => {
    for (const role of ["sales", "viewer"]) {
      h.role = role;
      expect(Object.keys(rowHrefs(await draw(SettingsHome as never)))).toEqual(["business", "account"]);
    }
  });
  it("an old address (?section=...) goes on to /settings/all with every query word kept; nothing is lost", async () => {
    await expect(draw(SettingsHome as never, { section: "agent" })).rejects.toThrow(`redirect:${B}/settings/all?section=agent`);
    await expect(draw(SettingsHome as never, { section: "limits", range: "week" })).rejects.toThrow(`redirect:${B}/settings/all?section=limits&range=week`);
  });
  it("a quiet link to the old list stays while the groups are built", async () => {
    expect(await draw(SettingsHome as never)).toContain(`href="${B}/settings/all"`);
  });
});

describe("the group pages: a promise, at most four rows, ONE More", () => {
  it("Your business: details, team and profile (admins also get fields behind More); a Sales person has no business-details row", async () => {
    let html = await draw(BusinessGroup as never);
    expect(rowHrefs(html)).toMatchObject({ business: `${B}/settings/all?section=business`, members: `${B}/settings/all?section=members`, profile: `${B}/settings/all?section=profile`, fields: `${B}/settings/all?section=fields` });
    expect(html).toContain("More (1)");
    h.role = "sales";
    html = await draw(BusinessGroup as never);
    expect(Object.keys(rowHrefs(html))).toEqual(["members", "profile"]);
    expect(html).not.toContain("<details");
  });
  it("Your assistant: four rows on the training pages, employees, quote rules and Everything it did behind More; not for Sales or Viewers", async () => {
    const html = await draw(AssistantGroup as never);
    const r = rowHrefs(html);
    expect(Object.keys(r)).toEqual(["voice", "knowledge", "rules", "practice", "employees", "quotes", "activity"]);
    expect(r.voice).toBe(`${B}/ai-team/training?section=voice`);
    expect(html).toContain("More (3)");
    h.role = "viewer";
    await expect(draw(AssistantGroup as never)).rejects.toThrow("notFound");
  });
  it("Calls and messages: phone number, night hours (Owner only), alerts, limits; do-not-call behind More; an Admin has no night-hours row", async () => {
    let r = rowHrefs(await draw(CallsGroup as never));
    expect(Object.keys(r)).toEqual(["phone", "night", "alerts", "limits", "dnc"]);
    expect(r.night).toBe(`${B}/settings/all?section=agent`);
    h.role = "admin";
    r = rowHrefs(await draw(CallsGroup as never));
    expect(Object.keys(r)).not.toContain("night");
    h.role = "sales";
    await expect(draw(CallsGroup as never)).rejects.toThrow("notFound");
  });
  it("Account and safety: sign-in, what we keep, your data, language for everybody; developers and connected apps behind More for admins only", async () => {
    let r = rowHrefs(await draw(AccountGroup as never));
    expect(Object.keys(r)).toEqual(["security", "privacy", "data", "language", "developers", "integrations"]);
    h.role = "sales";
    r = rowHrefs(await draw(AccountGroup as never));
    expect(Object.keys(r)).toEqual(["security", "privacy", "data", "language"]);
  });
  it("a row for a feature that is off is not drawn (no dead link)", async () => {
    vi.stubEnv("EMPLOYEES", "");
    vi.stubEnv("APP_V4", "");
    vi.stubEnv("JOBS", "");
    expect(Object.keys(rowHrefs(await draw(AssistantGroup as never)))).toEqual(["voice", "knowledge", "rules", "practice", "quotes"]);
    expect(Object.keys(rowHrefs(await draw(CallsGroup as never)))).toEqual(["phone", "night"]);
  });
  it("no group page has more than four rows before More", async () => {
    for (const page of [BusinessGroup, AssistantGroup, CallsGroup, AccountGroup]) {
      const html = await draw(page as never);
      const first = html.split("<details")[0];
      expect(Object.keys(rowHrefs(first)).length).toBeLessThanOrEqual(4);
    }
  });
});
