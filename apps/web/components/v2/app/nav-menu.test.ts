import { describe, expect, it } from "vitest";

import { FOOT, MENU, MENU_GROUPS, NAV, activeMenuId, hrefOf, menuBar, menuGroups, menuGroupsV6, activeV6Id, menuItemId, menuOfPage, tabsOf, type PackFrame, type Role } from "./nav";

const T = "22222222-2222-2222-2222-222222222222";
const ROLES: Role[] = ["owner", "admin", "sales", "viewer"];
const pack = (modules: string[], coreTab: string, labels: Record<string, string> = {}): PackFrame => ({ name: "X", accent: "sky_blue", validated: true, coreTab, modules, labels });
/** The modules of the three business types (packages/packs): what each one switches on. */
const TEXTILES = pack(["today", "enquiries", "quotes", "orders", "visits", "office", "contacts", "catalogue", "inbox", "reports", "integrations", "lead_finder", "followups"], "quotes");
const CONSTRUCTION = pack(["today", "enquiries", "quotes", "orders", "deliveries", "visits", "office", "contacts", "materials", "sites", "dues", "campaigns", "inbox", "reports", "integrations", "lead_finder", "catalogue"], "orders");
const EDUCATION = pack(["today", "enquiries", "visits", "office", "contacts", "fees", "programmes", "campaigns", "inbox", "reports", "integrations"], "fees", { "nav.item.visits": "Campus visits", "nav.item.sarees": "Programmes" });
const PACKS: [string, PackFrame | null][] = [["no business type", null], ["textiles", TEXTILES], ["construction", CONSTRUCTION], ["education", EDUCATION]];
const rows = (role: Role, view: PackFrame | null) => menuGroups(role, view).flatMap((g) => g.items);
const ids = (role: Role, view: PackFrame | null, group?: string) => menuGroups(role, view).filter((g) => !group || g.id === group).flatMap((g) => g.items.map((i) => i.id));

describe("sidebar v2 (owner-approved design, 5 Nov 2026): five groups", () => {
  it("are Overview, Sell, Business, AI team and Setup, in that order, and every row belongs to one of them", () => {
    expect(MENU_GROUPS.map((g) => g.label)).toEqual(["Overview", "Sell", "Business", "AI team", "Setup"]);
    for (const m of MENU) expect(MENU_GROUPS.map((g) => g.id), m.id).toContain(m.group);
    expect(FOOT.map((i) => i.id)).toEqual(["settings"]);
  });

  it("every page of the menu table is a tab of exactly one row: nothing is lost, nothing is twice", () => {
    const pages = [...NAV.flatMap((g) => g.items), ...FOOT].map((i) => i.id);
    const members = MENU.flatMap((m) => m.members);
    expect(new Set(members).size).toBe(members.length);
    expect([...members].sort()).toEqual([...pages].sort());
    for (const id of pages) expect(menuOfPage(id), id).not.toBeNull();
  });

  it.each(ROLES.flatMap((r) => PACKS.map(([n, p]) => [r, n, p] as const)))("%s, %s: Today first, Settings in Setup, every row an m- row (Settings keeps its id)", (role, _n, view) => {
    const all = rows(role, view);
    expect(all[0]?.id).toBe("m-today");
    expect(ids(role, view, "setup")).toContain("settings");
    expect(all.every((i) => i.id.startsWith("m-") || i.id === "settings")).toBe(true);
  });

  it("Overview is Today, Reports and Talk to assistant (a page of its own, owner rule 6 Nov)", () => {
    expect(ids("owner", TEXTILES, "overview")).toEqual(["m-today", "m-reports", "m-assistant"]); // Reports under Today (owner, 5 Nov)
    expect(hrefOf(rows("owner", TEXTILES).find((i) => i.id === "m-assistant")!, T)).toBe(`/app/tenants/${T}/talk`);
    expect(activeMenuId(`/app/tenants/${T}`, null)).toBe("m-today");
  });

  it("Sell is Leads, Find customers, Calls, Chats, Follow-ups and Visits; Find customers only where the Lead Finder is", () => {
    expect(ids("owner", TEXTILES, "sell")).toEqual(["m-leads", "m-find", "m-calls", "m-chats", "m-followups", "m-visits"]);
    expect(ids("owner", EDUCATION, "sell")).not.toContain("m-find");
    expect(ids("viewer", TEXTILES, "sell")).toEqual(["m-leads", "m-followups", "m-visits"]); // a Viewer has no chats, no calls, no finder
  });

  it("Business follows the business type: sarees, building materials, a school", () => {
    expect(ids("owner", TEXTILES, "business")).toEqual(["m-catalogue", "m-quotes", "m-orders"]);
    expect(ids("owner", CONSTRUCTION, "business")).toEqual(["m-catalogue", "m-quotes", "m-orders", "m-trips", "m-dues"]);
    expect(ids("owner", EDUCATION, "business")).toEqual(["m-catalogue", "m-admissions", "m-students", "m-fees", "m-notices"]);
    // the business type's own word wins for the rows that have one: "Campus visits", "Programmes"
    const school = rows("owner", EDUCATION);
    expect(school.find((i) => i.id === "m-visits")?.labelOf).toBe("visits");
    expect(school.find((i) => i.id === "m-catalogue")?.labelOf).toBe("sarees");
  });

  it("AI team is My AI team, Train how it talks (the Owner's) and Phone number (Owner, Admin); Setup is Lead sources (with Lead Desk) and Settings", () => {
    expect(ids("owner", TEXTILES, "aiteam")).toEqual(["m-aiteam", "m-train", "m-phone"]);
    expect(ids("admin", TEXTILES, "aiteam")).toEqual(["m-aiteam", "m-phone"]);
    expect(ids("sales", TEXTILES, "aiteam")).toEqual(["m-aiteam"]);
    expect(hrefOf(rows("owner", TEXTILES).find((i) => i.id === "m-train")!, T)).toBe(`/app/tenants/${T}/ai-team/training`);
    expect(hrefOf(rows("owner", TEXTILES).find((i) => i.id === "m-phone")!, T)).toBe(`/app/tenants/${T}/phone-number`); // the calling number, not WhatsApp (owner, 5 Nov)
    expect(ids("owner", TEXTILES, "setup")).toEqual(["settings"]);
    expect(ids("owner", { ...TEXTILES, features: ["leads"] }, "setup")).toEqual(["m-sources", "settings"]);
  });

  it("the rows that show a number say which one (C1's nav-counts)", () => {
    const counted = Object.fromEntries(rows("owner", TEXTILES).filter((i) => i.count).map((i) => [i.id, i.count]));
    expect(counted).toEqual({ "m-today": "today", "m-leads": "leads", "m-calls": "calls", "m-chats": "chats", "m-followups": "followups", "m-visits": "visits", "m-quotes": "quotes", "m-aiteam": "aiteam" });
  });

  it("the phone's bar is Today, Leads, Chats and Calls; the rest is in More", () => {
    expect(menuBar("owner", TEXTILES).map((i) => i.id)).toEqual(["m-today", "m-leads", "m-chats", "m-calls"]);
    expect(menuBar("viewer", TEXTILES).map((i) => i.id)).toEqual(["m-today", "m-leads"]);
  });

  it("every page belongs to the row it is a tab of (the marker stays right), and a link to a Settings section never takes the marker", () => {
    const at = (p: string, tab: string | null = null) => activeMenuId(`/app/tenants/${T}${p}`, tab);
    expect(at("")).toBe("m-today");
    expect(at("", "leads")).toBe("m-leads");
    expect(at("", "companies")).toBe("m-leads");
    expect(at("/leads/x")).toBe("m-leads");
    expect(at("/retailers")).toBe("m-find");
    expect(at("/outbox")).toBe("m-chats");
    expect(at("/chats/x")).toBe("m-chats");
    expect(at("/followups/policy")).toBe("m-followups");
    expect(at("/campaigns")).toBe("m-calls");
    expect(at("/office/live")).toBe("m-calls");
    expect(at("/visits")).toBe("m-visits");
    expect(at("/enquiries/x")).toBe("m-quotes");
    expect(at("/orders/abc")).toBe("m-orders");
    expect(at("/orders/trips")).toBe("m-trips");
    expect(at("/price-list")).toBe("m-catalogue");
    expect(at("/materials")).toBe("m-catalogue");
    expect(at("/report")).toBe("m-reports");
    expect(at("/office")).toBe("m-aiteam"); // the old address (it redirects to /ai-team)
    expect(at("/ai-team")).toBe("m-aiteam");
    expect(at("/ai-team/training")).toBe("m-train");
    expect(at("/talk")).toBe("m-assistant");
    expect(at("/agents")).toBe("m-aiteam");
    expect(at("/integrations")).toBe("m-phone");
    expect(at("/integrations/whatsapp")).toBe("m-phone");
    expect(at("/phone-number")).toBe("m-phone");
    expect(at("/settings")).toBe("settings");
    expect(at("/team")).toBe("settings");
    expect(at("/plans")).toBe("settings");
    expect(at("/nothing-here")).toBeNull();
    expect(menuItemId(MENU[0])).toBe("m-today");
  });
});

describe("the parts that need a feature flag (night 4: Lead Desk, Ask your assistant to do it)", () => {
  const withFeatures = (features: string[]): PackFrame => ({ ...TEXTILES, features, modules: features.includes("leads") ? [...TEXTILES.modules, "lead_desk"] : TEXTILES.modules }); // what packFrame() sends
  it("are not offered while their flag is off, in any business type", () => {
    for (const [, view] of PACKS) {
      const calls = tabsOf(MENU.find((m) => m.id === "calls")!, "owner", view).map((t) => t.id);
      expect(calls).not.toContain("tasks");
      expect(calls).not.toContain("outreach");
      const leads = tabsOf(MENU.find((m) => m.id === "leads")!, "owner", view).map((t) => t.id);
      expect(leads).not.toContain("leaddesk");
      expect(leads).toContain("leads"); // without Lead Desk the old Leads screen is the list
    }
  });
  it("show up as tabs of Leads and Calls when on, for the roles that may use them", () => {
    const view = withFeatures(["leads", "outreach", "tasks"]);
    const tab = (menu: string, role: Role) => tabsOf(MENU.find((m) => m.id === menu)!, role, view).map((t) => t.id);
    expect(tab("leads", "owner").slice(0, 3)).toEqual(["leaddesk", "customers", "import"]); // ONE tab for the list page and the one-person form (a second entry would grow a shared chunk of nine pages that have no room)
    expect(tab("leads", "owner")).not.toContain("leads"); // one list of leads while Lead Desk is on
    expect(tab("leads", "viewer")).not.toContain("import");
    expect(tab("calls", "owner")).toEqual(["outreach", "outreachrules", "tasks", "live"]);
    expect(tab("reports", "owner")).toEqual(["report", "leadreport"]);
    expect(tab("sources", "admin")).toEqual(["lead-sources"]);
    expect(tab("sources", "sales")).toEqual([]);
  });
  it("their addresses belong to the right row", () => {
    for (const [path, menu] of [["/lead-desk", "m-leads"], ["/import", "m-leads"], ["/outreach", "m-calls"], ["/tasks", "m-calls"], ["/lead-report", "m-reports"], ["/lead-sources", "m-sources"], ["/lead-setup", "m-today"]] as const) {
      expect(activeMenuId(`/app/tenants/11111111-1111-1111-1111-111111111111${path}`, null), path).toBe(menu);
    }
  });
});

describe("Usage and Billing (owner, 5 Dec 2026; planner: both rows once paid plans start)", () => {
  const ids = (role: "owner" | "admin" | "sales", view: PackFrame) => menuGroupsV6(role, view).flatMap((g) => g.items).map((i) => i.id);
  it("Usage is offered to the owner and the admin whenever its feature is on, with early access on or off; never to sales", () => {
    for (const early of [[], ["early_access"]]) {
      expect(ids("owner", { ...TEXTILES, features: ["usage", ...early] })).toContain("v6-usage");
      expect(ids("admin", { ...TEXTILES, features: ["usage", ...early] })).toContain("v6-usage");
      expect(ids("sales", { ...TEXTILES, features: ["usage", ...early] })).not.toContain("v6-usage");
    }
    expect(ids("owner", { ...TEXTILES, features: [] })).not.toContain("v6-usage");
  });
  it("Billing is offered only while early access is OFF; when it ends (paid plans, Feb 2027) the menu has BOTH a Usage row and a Billing row", () => {
    expect(ids("owner", { ...TEXTILES, features: ["usage", "early_access"] })).not.toContain("v6-billing");
    const both = ids("owner", { ...TEXTILES, features: ["usage"] });
    expect(both).toContain("v6-usage");
    expect(both).toContain("v6-billing");
  });
  it("both sit in the Setup group, Usage first", () => {
    const setup = menuGroupsV6("owner", { ...TEXTILES, features: ["usage"] }).find((g) => g.items.some((i) => i.id === "v6-usage"));
    const order = (setup?.items ?? []).map((i) => i.id);
    expect(order.indexOf("v6-usage")).toBeGreaterThan(-1);
    expect(order.indexOf("v6-usage")).toBeLessThan(order.indexOf("v6-billing"));
  });
});

describe("free early access: the Billing row (owner's launch scope, 18 Nov)", () => {
  const ids = (view: PackFrame) => menuGroupsV6("owner", view).flatMap((g) => g.items).map((i) => i.id);
  it("is in the v6 menu, and is not offered when the feature early_access is on", () => {
    expect(ids({ ...TEXTILES, features: [] })).toContain("v6-billing");
    expect(ids({ ...TEXTILES, features: ["early_access"] })).not.toContain("v6-billing");
  });
});

describe("What you sell replaces Catalogue (planner, 19 Nov; JOBS on only)", () => {
  const view = (features: string[]): PackFrame => ({ ...TEXTILES, features });
  const rows = (v: PackFrame) => menuGroupsV6("owner", v).flatMap((g) => g.items);
  it("JOBS off: the Catalogue row is where it was and there is no What you sell row", () => {
    const off = rows(view([]));
    expect(off.map((i) => i.id)).toContain("v6-catalogue");
    expect(off.map((i) => i.id)).not.toContain("v6-sell");
  });
  it("JOBS on: What you sell takes the Catalogue's place in the Setup group, and goes to its own page", () => {
    const groups = menuGroupsV6("owner", view(["jobs"]));
    const setup = groups.find((g) => g.id === "d-setup")!.items.map((i) => i.id);
    expect(setup).toEqual(["v6-sell", "v6-connectors", "v6-phone", "v6-billing", "v6-settings"]);
    const sell = groups.flatMap((g) => g.items).find((i) => i.id === "v6-sell")!;
    expect(sell.label).toBe("What you sell");
    expect(sell.path).toBe("/what-you-sell");
  });
  it("every role reads it (Sales and Viewer too)", () => {
    for (const role of ["owner", "admin", "sales", "viewer"] as const) expect(menuGroupsV6(role, view(["jobs"])).flatMap((g) => g.items).map((i) => i.id), role).toContain("v6-sell");
  });
});

describe("Jobs replaces Office / AI team (planner, 19 Nov; JOBS on only)", () => {
  const view = (features: string[]): PackFrame => ({ ...TEXTILES, features, modules: [...TEXTILES.modules, "office"] });
  const rows = (v: PackFrame) => menuGroupsV6("owner", v).flatMap((g) => g.items);
  it("JOBS off: no Jobs row, and the Office tab stays under My assistant as it was", () => {
    expect(rows(view([])).map((i) => i.id)).not.toContain("v6-jobs");
    expect(rows(view([])).find((i) => i.id === "v6-myassistant")?.members).toContain("office");
  });
  it("JOBS on: the Jobs row is there, and Office / AI team is not offered any more (its address still opens, and goes to Jobs)", () => {
    const on = rows(view(["jobs"]));
    expect(on.map((i) => i.id)).toContain("v6-jobs");
    expect(on.find((i) => i.id === "v6-jobs")?.label).toBe("AI Team");
    expect(on.find((i) => i.id === "v6-myassistant")?.members ?? []).not.toContain("office");
    expect(menuGroups("owner", view(["jobs"])).flatMap((g) => g.items).find((i) => i.id === "m-aiteam")).toBeUndefined();
  });
});

describe("ONE Connectors row (owner 5 Dec 2026): every old address still lights it", () => {
  const view = { modules: ["enquiries", "inbox", "reports", "lead_finder", "integrations"], features: ["app_v4", "outreach", "leads", "connectors", "developers", "jobs", "campaigns_all", "instant_leads"] } as unknown as Parameters<typeof menuGroupsV6>[1];
  const groups = menuGroupsV6("owner", view);
  it.each([["/connectors", "v6-connectors"], ["/lead-sources", "v6-connectors"], ["/integrations/whatsapp", "v6-connectors"], ["/developers", "v6-connectors"], ["/instant-leads", "v6-instant"], ["/phone-number", "v6-phone"]])("%s lights %s", (rest, row) => {
    expect(activeV6Id(groups, `/app/tenants/${T}${rest}`, null)).toBe(row);
  });
  it("Connectors sits in Setup after What you sell; Instant leads keeps only its own pages; there is no Developers row", () => {
    const setup = groups.find((g) => g.id === "d-setup")!.items.map((i) => i.id);
    expect(setup.indexOf("v6-connectors")).toBe(setup.indexOf("v6-sell") + 1);
    expect(groups.flatMap((g) => g.items).find((i) => i.id === "v6-instant")!.members).toEqual(["instant-activity", "instant-queue", "leadreport"]);
    expect(groups.flatMap((g) => g.items).map((i) => i.id)).not.toContain("v6-developers");
  });
  it("Connectors has its own icon (the link), not the plug that Instant leads keeps", () => {
    const items = groups.flatMap((g) => g.items);
    expect(items.find((i) => i.id === "v6-connectors")!.icon).toBe("sources");
    expect(items.find((i) => i.id === "v6-instant")!.icon).toBe("integrations");
  });
});

describe("CONNECT_V2_SCREENS: the row 'Connectors' and its first tab are ONE page, 'Connect your tools' (owner 5 Dec 2026)", () => {
  const view = { modules: ["enquiries", "inbox", "reports", "lead_finder", "integrations"], features: ["app_v4", "outreach", "leads", "connectors", "developers", "jobs", "campaigns_all", "instant_leads"] } as unknown as Parameters<typeof menuGroupsV6>[1];
  const row = (connect: boolean) => menuGroupsV6("owner", view, connect).flatMap((g) => g.items).find((i) => i.id === "v6-connectors")!;
  it("the sidebar row opens the new page (/lead-sources) first; the old Connectors page stays a member so the row is lit there too", () => {
    expect(row(true).path).toBe("/lead-sources");
    expect(row(true).members).toEqual(["lead-sources", "connectors", "integrations", "developers"]);
    expect(activeV6Id(menuGroupsV6("owner", view, true), `/app/tenants/${T}/connectors`, null)).toBe("v6-connectors");
  });
  it("with the flag off nothing changes: the row opens the old Connectors page first", () => {
    expect(row(false).path).toBe("/connectors");
    expect(row(false).members).toEqual(["connectors", "lead-sources", "integrations", "developers"]);
  });
});
