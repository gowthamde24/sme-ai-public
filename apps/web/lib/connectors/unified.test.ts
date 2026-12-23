import { describe, expect, it } from "vitest";

import type { CalendarsPage } from "@/lib/api/commerce-notify";
import type { Card as ResultCard, ConnectorsPage } from "@/lib/api/crm-push";
import type { CalendarStatus } from "@/lib/api/google-calendar";
import { SAMPLE_PAGE } from "@/lib/crm-push/sample";
import type { Card as LeadCard, CardKind } from "@/lib/sources/types";

import { calendarTools, leadTools, pullTools, resultTools, rowPlace, rowsOf, sections, webTools, type Sections } from "./unified";
import { whenWords } from "./when";

const card = (kind: CardKind, over: Partial<LeadCard> = {}): LeadCard => ({ kind, status: "not_connected", headline: "", detail: null, received7d: 0, lastReceivedAt: null, state: "off", receivedTotal: 0, available: true, ...over }) as LeadCard;
const sample = (type: string) => SAMPLE_PAGE.items.find((c) => c.type === type) as ResultCard;
const result = (type: string, label: string, over: Partial<ResultCard> = {}): ResultCard => ({ ...sample("leadsquared"), type, label, state: "not_connected", credentials: [], settings: [], needsSetup: null, oauthStart: false, connection: null, ...over });
const page = (...items: ResultCard[]): ConnectorsPage => ({ ...SAMPLE_PAGE, available: true, items });
const gcal = (over: Partial<CalendarStatus> = {}): CalendarStatus => ({ configured: true, connected: false, status: "not_connected", googleEmail: null, writeEvents: false, blockBusy: false, lastSyncedAt: null, lastError: null, ...over });

describe("lead tools: one row for each available place, the first four shown, the rest under More tools", () => {
  it("puts the four first places first in their own order, with step screens, and the others after them behind More tools", () => {
    const tools = leadTools([card("indiamart"), card("whatsapp"), card("sheets"), card("google_ads"), card("meta"), card("website"), card("files")]);
    expect(tools.map((t) => t.id)).toEqual(["sheet", "form", "facebook", "whatsapp", "google_ads", "indiamart", "files"]);
    expect(tools.filter((t) => !t.more).map((t) => t.id)).toEqual(["sheet", "form", "facebook", "whatsapp"]);
    expect(tools.filter((t) => !t.more).every((t) => t.steps)).toBe(true);
    const more = tools.filter((t) => t.more);
    expect(more.every((t) => !t.steps && t.group === "in" && t.oauth === null)).toBe(true);
    expect(more.map((t) => t.href)).toEqual(["/lead-sources?tool=google_ads", "/lead-sources?tool=indiamart", "/lead-sources?tool=files"]);
  });
  it("every tool names its mark (the sheet, the form, Facebook, WhatsApp, Google Ads, a file ...)", () => {
    const tools = leadTools([card("sheets"), card("website"), card("meta"), card("whatsapp"), card("google_ads"), card("files"), card("email_forward")]);
    expect(Object.fromEntries(tools.map((t) => [t.id, t.mark]))).toEqual({ sheet: "sheets", form: "website", facebook: "meta", whatsapp: "whatsapp", google_ads: "google_ads", files: "files", portals: "email_forward" });
  });
  it("maps connected, waiting and not connected; a connected one has its count and 'Change'", () => {
    const [sheet] = leadTools([card("sheets", { status: "connected", state: "connected", received7d: 14, lastReceivedAt: "2026-12-04T10:00:00Z" })]);
    expect(sheet).toMatchObject({ state: "connected", received7d: 14, action: "change", href: "/lead-sources?tool=google_sheets" });
    expect(leadTools([card("meta")])[0]).toMatchObject({ state: "not_connected", action: "setup", reason: null });
  });
  it("a stopped one says why in the API's own words and offers the fix; the reason code follows the fix", () => {
    const [fb] = leadTools([card("meta", { status: "needs_attention", state: "needs_attention", problem: { message: "Facebook asked you to sign in again.", fix: "oauth" } })]);
    expect(fb).toMatchObject({ state: "needs_attention", action: "reconnect", reason: "signin_again", problemText: "Facebook asked you to sign in again." });
    expect(leadTools([card("website", { state: "paused", status: "connected" })])[0]).toMatchObject({ state: "needs_attention", reason: "paused" });
    expect(leadTools([card("sheets", { status: "needs_attention", state: "needs_attention", problem: { message: "x", fix: "paste_key" } })])[0].reason).toBe("key_rejected");
  });
  it("a place that is switched off or coming soon is not drawn at all", () => {
    expect(leadTools([card("meta", { available: false }), card("sheets", { status: "coming_soon" })])).toEqual([]);
  });
});

describe("result tools: one row each, no webhooks, nothing we have not registered with", () => {
  it("shows Google Sheets, HubSpot, Zoho and Pipedrive first and every other tool behind More tools", () => {
    const tools = resultTools(page(result("salesforce", "Salesforce"), result("zoho_crm", "Zoho CRM"), result("pipedrive", "Pipedrive"), sample("hubspot"), result("google_sheets", "Google Sheets")));
    expect(tools.map((t) => t.id)).toEqual(["out-google_sheets", "out-hubspot", "out-zoho_crm", "out-pipedrive", "out-salesforce"]);
    expect(tools.map((t) => t.more)).toEqual([false, false, false, false, true]);
    expect(tools.map((t) => t.mark)).toEqual(["google_sheets", "hubspot", "zoho_crm", "pipedrive", "salesforce"]);
    expect(tools[1]).toMatchObject({ group: "out", state: "connected", label: "HubSpot", steps: false, action: "change", href: "/lead-sources?tool=hubspot" });
  });
  it("a tool that needs setup by us, and the web address (webhook), are not drawn", () => {
    const tools = resultTools(page(result("zoho_crm", "Zoho CRM", { state: "needs_setup", needsSetup: "We still need to register Stack19 with Zoho." }), result("webhook", "Web address"), result("web_address", "Web address"), sample("hubspot")));
    expect(tools.map((t) => t.id)).toEqual(["out-hubspot"]);
  });
  it("a tool you sign in to has ONE Connect button that starts the sign-in; once connected it is Change and the key form is not asked for", () => {
    const [zoho] = resultTools(page(result("zoho_crm", "Zoho CRM", { oauthStart: true })));
    expect(zoho).toMatchObject({ state: "not_connected", action: "connect", oauth: "zoho_crm" });
    const [sf] = resultTools(page(result("salesforce", "Salesforce", { oauthStart: true })));
    expect(sf).toMatchObject({ action: "connect", oauth: "salesforce", more: true, variants: [] });
    expect(resultTools(page(result("hubspot", "HubSpot", { oauthStart: true, oauthVariants: ["eu"] })))[0]).toMatchObject({ oauth: "hubspot", variants: ["eu"], action: "connect", more: false });
    expect(resultTools(page(result("salesforce", "Salesforce", { oauthStart: true, oauthVariants: ["my_domain", "sandbox"] })))[0].variants).toEqual(["sandbox"]); // the address choice needs an address typed: only on the card's Advanced line
    const [done] = resultTools(page(result("zoho_crm", "Zoho CRM", { oauthStart: true, state: "connected", connection: sample("hubspot").connection })));
    expect(done).toMatchObject({ state: "connected", action: "change", oauth: null });
    expect(resultTools(page(result("hubspot", "HubSpot")))[0]).toMatchObject({ action: "setup", oauth: null }); // a key tool opens its steps
  });
  it("a connection that needs a fresh sign-in says so and offers the same Connect button; a failing key tool says its key was refused", () => {
    const failing = { ...(sample("hubspot").connection as NonNullable<ResultCard["connection"]>), failing: true, lastTest: { at: "2026-12-04T10:00:00Z", ok: false, reason: "auth" as const } };
    const [zoho] = resultTools(page(result("zoho_crm", "Zoho CRM", { oauthStart: true, state: "connected", connection: failing })));
    expect(zoho).toMatchObject({ state: "needs_attention", reason: "signin_again", action: "connect", oauth: "zoho_crm" });
    expect(resultTools(page({ ...sample("hubspot"), connection: failing }))[0]).toMatchObject({ state: "needs_attention", reason: "key_rejected", action: "reconnect", oauth: null });
    const slow = { ...failing, lastTest: { at: "2026-12-04T10:00:00Z", ok: false, reason: "timeout" as const } };
    expect(resultTools(page({ ...sample("hubspot"), connection: slow }))[0].reason).toBe("slow");
  });
  it("draws nothing for a switched-off part (null, not available, or empty)", () => {
    expect(resultTools(null)).toEqual([]);
    expect(resultTools({ ...SAMPLE_PAGE, available: false })).toEqual([]);
    expect(resultTools({ ...SAMPLE_PAGE, items: [] })).toEqual([]);
  });
});

describe("calendar tools: Google Calendar first, Calendly and Cal.com behind More tools, never Outlook", () => {
  const base = { name: "", label: "", last4: "", bookingLink: "", shareLink: false, consentQuestion: "", writeEvents: false, blockBusy: false, health: "ok" as const, lastEventAt: null, lastSyncedAt: null, lastError: null, booked: 0, cancelled: 0, needsPerson: 0 };
  const cal = (kind: "calendly" | "calcom" | "outlook", over: Partial<CalendarsPage["items"][number]> = {}): CalendarsPage["items"][number] => ({ ...base, kind, state: "not_connected", ...over });
  it("Google Calendar has ONE Connect button until it is connected; a revoked permission says to sign in again; one that is not switched on is not drawn", () => {
    expect(calendarTools(null, gcal())[0]).toMatchObject({ id: "google_calendar", mark: "google_calendar", state: "not_connected", action: "connect", oauth: "google_calendar", more: false });
    expect(calendarTools(null, gcal({ connected: true, status: "connected" }))[0]).toMatchObject({ state: "connected", action: "change", oauth: null });
    expect(calendarTools(null, gcal({ status: "needs_reconnect" }))[0]).toMatchObject({ state: "needs_attention", reason: "signin_again", action: "connect", oauth: "google_calendar" });
    expect(calendarTools(null, gcal({ configured: false }))).toEqual([]);
    expect(calendarTools(null, null)).toEqual([]);
  });
  it("Calendly and Cal.com are a row each, behind More tools; Outlook is never offered; one we are not registered with is not drawn", () => {
    const tools = calendarTools({ needsPerson: [], items: [cal("calendly", { state: "connected" }), cal("calcom"), cal("outlook", { state: "connected", health: "needs_reconnect" })] });
    expect(tools.map((t) => [t.id, t.state, t.more])).toEqual([["calendly", "connected", true], ["calcom", "not_connected", true]]);
    expect(tools.map((t) => t.href)).toEqual(["/lead-sources?tool=calendly", "/lead-sources?tool=calcom"]); // their own card opens in the side panel, not on the old page
    expect(calendarTools({ needsPerson: [], items: [cal("calendly", { state: "needs_setup" })] })).toEqual([]);
    expect(calendarTools({ needsPerson: [], items: [cal("calendly", { state: "connected", health: "needs_reconnect" })] })[0]).toMatchObject({ state: "needs_attention", reason: "signin_again" });
  });
  it("draws nothing for a switched-off part", () => {
    expect(calendarTools(null)).toEqual([]);
    expect(calendarTools({ items: [], needsPerson: [] })).toEqual([]);
  });
});

describe("sections", () => {
  it("keeps the order in, out, calendar and leaves out an empty one", () => {
    expect(sections({ leads: [card("sheets")], results: null, calendars: null }).map((x) => x.group)).toEqual(["in"]);
    expect(sections({ leads: [card("sheets")], results: page(sample("hubspot")), calendars: null, google: gcal() }).map((x) => x.group)).toEqual(["in", "out", "cal"]);
    expect(sections({ leads: null, results: null, calendars: null })).toEqual([]);
  });
});

describe("whenWords", () => {
  const now = Date.parse("2026-12-04T12:00:00Z");
  it("says it in the person's language", () => {
    expect(whenWords("2026-12-04T10:00:00Z", "en", now)).toBe("2 hours ago");
    expect(whenWords("2026-12-03T12:00:00Z", "en", now)).toBe("yesterday");
    expect(whenWords("2026-12-04T10:00:00Z", "hi", now)).toMatch(/घंटे/);
    expect(whenWords("2026-12-04T11:59:40Z", "en", now)).toBe("now");
    expect(whenWords("not a date", "en", now)).toBe("");
  });
});

describe("the technical fold: the web address and the address-based lead cards", () => {
  it("'Send results to a web address' is one technical row, only where the API has web addresses; it is Connected once there is one", () => {
    expect(webTools(null)).toEqual([]);
    const [none] = webTools({ count: 0 });
    expect(none).toMatchObject({ id: "out-web_address", group: "out", mark: "web_address", technical: true, more: false, state: "not_connected", action: "setup", href: "/developers?tab=hooks" });
    expect(webTools({ count: 2 })[0]).toMatchObject({ state: "connected", action: "change" });
    const s = sections({ leads: null, results: null, calendars: null, webhooks: { count: 0 } });
    expect(s.find((x) => x.group === "out")?.tools.map((x) => x.id)).toEqual(["out-web_address"]);
  });
  it("no other tool is technical, and the forwarding address of the portals is (it sits in the fold, not among the main tools or More tools)", () => {
    const tools = leadTools([card("email_forward"), card("website")]);
    expect(tools.find((x) => x.id === "portals")).toMatchObject({ technical: true, more: false });
    expect(tools.filter((x) => x.technical).map((x) => x.id)).toEqual(["portals"]);
  });
});

describe("one tool in both directions: the same card is a second row under 'Get leads from' (owner, 5 Dec 2026)", () => {
  const conn = (pull: object | null) => ({ ...(sample("leadsquared").connection as object), id: "c1", active: true, failing: false, lastDeliveredAt: null, pull }) as never;
  const crm = (type: string, label: string, over: Partial<ResultCard> = {}) => result(type, label, { oauthStart: true, canPull: true, ...over });
  it("a CRM whose card says can_pull has a lead row of the SAME card: connected, it carries whether new leads are brought in and when they were last read; its button opens that card", () => {
    const on = { on: true, since: "2026-12-05T10:00:00Z", lastAt: "2026-12-05T11:05:00Z", lastError: null, received: 2, lastReceivedAt: null, everyMin: 5, fastAllowed: false, readNowAt: null };
    const [row] = pullTools(page(crm("zoho_crm", "Zoho CRM", { state: "connected", connection: conn(on) })));
    expect(row).toMatchObject({ id: "in-zoho_crm", group: "in", mark: "zoho_crm", state: "connected", action: "change", href: "/lead-sources?tool=zoho_crm", oauth: null, pull: { on: true, lastAt: "2026-12-05T11:05:00Z" } });
    expect(pullTools(page(crm("zoho_crm", "Zoho CRM", { state: "connected", connection: conn({ ...on, on: false }) })))[0].pull).toEqual({ on: false, lastAt: "2026-12-05T11:05:00Z" });
  });
  it("not connected: the same single sign-in as the 'Send results to' row (Connect in both); a tool that cannot pull has no lead row; a tool we have not registered with has none", () => {
    const [row] = pullTools(page(crm("zoho_crm", "Zoho CRM")));
    expect(row).toMatchObject({ state: "not_connected", action: "connect", oauth: "zoho_crm", pull: null });
    expect(pullTools(page(result("salesforce", "Salesforce", { oauthStart: true, canPull: false })))).toEqual([]);
    expect(pullTools(page(crm("zoho_crm", "Zoho CRM", { state: "needs_setup" })))).toEqual([]);
    expect(pullTools(null)).toEqual([]);
  });
  it("the sections put it after the lead places and keep the 'Send results to' row as it was (one underlying card, two rows)", () => {
    const p = page(crm("zoho_crm", "Zoho CRM"));
    const s = sections({ leads: [card("sheets")], results: p, calendars: null });
    expect(s.find((x) => x.group === "in")?.tools.map((x) => x.id)).toEqual(["sheet", "in-zoho_crm"]);
    expect(s.find((x) => x.group === "out")?.tools.map((x) => x.id)).toEqual(["out-zoho_crm"]);
  });
});

describe("the Google Sheet is ONE tool with two jobs: one name, one mark, told apart by a plain phrase", () => {
  it("the sheet leads come in from and the sheet results are saved into share the name key and the mark; each has its own job phrase and its own card", () => {
    const [inRow] = leadTools([card("sheets")]);
    const [outRow] = resultTools(page(result("google_sheets", "Google Sheets")));
    expect(inRow).toMatchObject({ nameKey: "sheet", mark: "sheets", job: "sheet.in", href: "/lead-sources?tool=google_sheets" });
    expect(outRow).toMatchObject({ nameKey: "sheet", label: null, mark: "google_sheets", job: "sheet.out", factKey: "sheet.out", href: "/lead-sources?tool=google_sheets" });
  });
});

describe("the order of the one list and where a row is drawn (owner, 23 Dec 2026)", () => {
  it("WhatsApp, the form, the sheet, the portals, HubSpot, Zoho, Pipedrive, then the rest; the portals are in the technical fold until they are connected", () => {
    const leads = [card("meta"), card("sheets"), card("indiamart"), card("email_forward"), card("website"), card("whatsapp")];
    const rows = rowsOf(sections({ leads, results: page(result("pipedrive", "Pipedrive"), result("salesforce", "Salesforce"), result("zoho_crm", "Zoho CRM"), result("hubspot", "HubSpot")), calendars: null }));
    expect(rows.map((r) => r.id)).toEqual(["whatsapp", "website", "google_sheets", "email_forward", "hubspot", "zoho_crm", "pipedrive", "meta", "indiamart", "salesforce"]);
    expect(rows.map(rowPlace)).toEqual(["main", "main", "main", "technical", "main", "main", "main", "main", "more", "more"]);
    const on = rowsOf(sections({ leads: [card("email_forward", { status: "connected", state: "connected" }), card("indiamart", { state: "paused", status: "connected" })], results: null, calendars: null }));
    expect(on.map(rowPlace)).toEqual(["main", "main"]);
  });
});

describe("the WhatsApp row on Owner and Admin's page (its number setup moved there from Integrations)", () => {
  const ids = (s: Sections) => s.flatMap((x) => x.tools.map((t) => t.id));
  it("is there even when WhatsApp is not a lead source for the workspace, so the setup can always be reached", () => {
    expect(ids(sections({ leads: [], results: null, calendars: null, whatsappSetup: true }))).toEqual(["whatsapp"]);
    expect(ids(sections({ leads: null, results: null, calendars: null, whatsappSetup: true }))).toEqual(["whatsapp"]);
    expect(rowsOf(sections({ leads: [], results: null, calendars: null, whatsappSetup: true })).map((r) => r.id)).toEqual(["whatsapp"]);
  });
  it("is not added without that, or twice", () => {
    expect(ids(sections({ leads: [], results: null, calendars: null }))).toEqual([]);
  });
});

describe("a paused results tool (console walk, 21 Dec 2026)", () => {
  it("says it is paused, never 'Sending your calls and leads'; an active one still says it sends", async () => {
    const { factOf } = await import("@/components/v2/app/connect/tool-text");
    const { appDict } = await import("@/i18n/app");
    const base = sample("hubspot");
    const connection = { ...(base.connection as NonNullable<ResultCard["connection"]>), failing: false };
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const d = appDict(lang) as Record<string, string>;
      const t = (k: string) => d[k] ?? k;
      const of = (active: boolean) => factOf(t, resultTools(page(result("hubspot", "HubSpot", { state: "connected", connection: { ...connection, active } })))[0]!, lang, 0);
      expect(of(false), lang).toBe(d["cx.f.out.paused"]);
      expect(of(true), lang).toBe(d["cx.f.out.on"]);
    }
  });
});
