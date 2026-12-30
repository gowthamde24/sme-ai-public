import { describe, expect, it } from "vitest";

import { activeV6Id, menuGroupsV6, menuGroups, type PackFrame } from "./nav";
import appStrings from "../../../i18n/strings/app.json";

/** The modules of each business type's pack (packages/packs/<type>/pack.json), as the API sends them. */
const BASE = ["today", "inbox", "contacts", "enquiries", "followups", "visits", "campaigns", "call_list", "reports", "office", "integrations"];
const pack = (modules: string[], features: string[] = []) => ({ name: "t", accent: "", validated: true, coreTab: "", modules, labels: {}, features }) as PackFrame;
const SCHOOL = pack([...BASE, "programmes", "fees", "dues", "lead_finder"]);
const BUILDER = pack([...BASE, "companies", "catalogue", "quotes", "orders", "deliveries", "sites", "dues", "lead_finder"]);
const SAREES = pack([...BASE, "companies", "catalogue", "quotes", "orders", "lead_finder"]);
const GENERAL = pack([...BASE, "catalogue"]);
const T = "/app/tenants/11111111-1111-4111-8111-111111111111";

const group = (view: PackFrame | null | undefined, id: string, role: "owner" | "sales" | "viewer" = "owner") => menuGroupsV6(role, view).find((g) => g.id === id)?.items.map((i) => i.label);
const ids = (view: PackFrame | null | undefined) => menuGroupsV6("owner", view).map((g) => g.id);

describe("a business type's own pages are in the side menu (30 Dec 2026)", () => {
  it("a school has School: Admissions, Students, Fees, Announcements, and no Business", () => {
    expect(group(SCHOOL, "d-school")).toEqual(["Admission board", "Students", "Fees", "Announcements"]);
    expect(group(SCHOOL, "business")).toBeUndefined();
  });
  it("a builder has Quotes, Orders, Trips and Dues; a saree shop has Quotes and Orders", () => {
    expect(group(BUILDER, "business")).toEqual(["Quotes", "Orders", "Trips", "Dues"]);
    expect(group(SAREES, "business")).toEqual(["Quotes", "Orders"]);
    expect(group(BUILDER, "d-school")).toBeUndefined();
    expect(group(SAREES, "d-school")).toBeUndefined();
  });
  it("a business with none of those pages, and a workspace with no business type, have exactly the menu they had", () => {
    expect(ids(GENERAL)).not.toContain("d-school");
    expect(ids(GENERAL)).not.toContain("business");
    expect(ids(null)).toEqual(ids(undefined));
    expect(ids(null)).not.toContain("business");
    expect(ids(null)).not.toContain("d-school");
  });
  it("at most five rows in a group", () => {
    for (const v of [SCHOOL, BUILDER, SAREES]) for (const g of menuGroupsV6("owner", v)) if (g.id === "d-school" || g.id === "business") expect(g.items.length).toBeLessThanOrEqual(5);
  });
  it("the pages are for the roles that may open them: a viewer is offered none", () => {
    expect(group(SCHOOL, "d-school", "viewer")).toBeUndefined();
    expect(group(BUILDER, "business", "viewer")).toBeUndefined();
    expect(group(SCHOOL, "d-school", "sales")).toEqual(["Admission board", "Students", "Fees", "Announcements"]);
  });
  it("each row opens its own page and is the current one on it (and on the pages under it)", () => {
    const rows = Object.fromEntries(menuGroupsV6("owner", SCHOOL).flatMap((g) => g.items).map((i) => [i.id, i.path]));
    expect(rows).toMatchObject({ admissions: "/admissions", students: "/students", fees: "/fees", announcements: "/announcements" });
    const school = menuGroupsV6("owner", SCHOOL);
    expect(activeV6Id(school, `${T}/students`, null)).toBe("students");
    expect(activeV6Id(school, `${T}/students/22222222-2222-4222-8222-222222222222`, null)).toBe("students");
    expect(activeV6Id(school, `${T}/fees/students/22222222-2222-4222-8222-222222222222`, null)).toBe("fees");
    expect(activeV6Id(school, `${T}/marks`, null)).toBe("announcements");
    const builder = menuGroupsV6("owner", BUILDER);
    expect(activeV6Id(builder, `${T}/orders/trips`, null)).toBe("trips");
    expect(activeV6Id(builder, `${T}/orders`, null)).toBe("orders");
    expect(activeV6Id(builder, `${T}/dues`, null)).toBe("dues");
  });
  it("the Dues row goes to Money first while the Money page is on", () => {
    const on = menuGroupsV6("owner", pack([...BUILDER.modules], ["app_v4"])).flatMap((g) => g.items).find((i) => i.id === "dues");
    expect(on?.path).toBe("/money");
    expect(on?.members).toEqual(["money", "dues"]);
  });
  it("⌘K already has every one of these pages (it draws the older menu's rows)", () => {
    const old = (v: PackFrame) => menuGroups("owner", v).flatMap((g) => g.items).map((i) => i.id);
    expect(old(SCHOOL)).toEqual(expect.arrayContaining(["m-admissions", "m-students", "m-fees", "m-notices"]));
    expect(old(BUILDER)).toEqual(expect.arrayContaining(["m-quotes", "m-orders", "m-trips", "m-dues"]));
    expect(old(SAREES)).toEqual(expect.arrayContaining(["m-quotes", "m-orders"]));
  });
  it("every new row and heading has its words in all four languages", () => {
    const strings = appStrings as Record<string, Record<string, unknown>>;
    for (const v of [SCHOOL, BUILDER]) {
      for (const g of menuGroupsV6("owner", v)) {
        if (g.id !== "d-school" && g.id !== "business") continue;
        for (const key of [`nav.group.${g.id}`, ...g.items.map((i) => `nav.item.${i.id}`)]) {
          for (const lang of ["en", "te", "hi", "kn"]) expect(typeof strings[key]?.[lang], `${key} ${lang}`).toBe("string");
        }
      }
    }
  });
});
