/**
 * "Connect your tools" (docs/contracts/connectors-v2.md): ONE list of tools over the families of connector APIs the app already reads: the lead-source cards (`GET /lead-sources/cards`), the results connectors (`GET /connectors`,
 * crm-push.md), the calendars (commerce-notify.md section D) and Google Calendar's own status. Owner's rule, 5 Dec 2026: ONE row for each tool (its own mark, its name, its state in one phrase, ONE button); the few most shops
 * start with are shown, every other available tool is in the "More tools" fold; a tool that is not open (the API says `available: false`, `coming_soon`, `needs_setup` = we have not registered with it yet, or a 404) is not drawn at all,
 * and webhooks, developer keys, Outlook and Instagram messages are not tools of a shop screen.
 * Pure: this file only maps what the APIs answered to one plain shape. It asks nothing and shows nothing.
 */
import type { CalendarsPage } from "@/lib/api/commerce-notify";
import { crmOf, type OauthCrm } from "@/lib/api/crm-oauth";
import type { ConnectorsPage, Card as ResultCard } from "@/lib/api/crm-push";
import type { CalendarStatus } from "@/lib/api/google-calendar";
import type { Card as LeadCard, CardAction, CardKind } from "@/lib/sources/types";

export type Group = "in" | "out" | "cal";
export type ToolState = "not_connected" | "connected" | "needs_attention";
/** The closed words a stopped tool is explained with; this app's own sentence for each, in the person's language. */
export const REASONS = ["signin_again", "not_shared", "key_rejected", "address_changed", "no_tick_box", "paused", "slow", "other"] as const;
export type Reason = (typeof REASONS)[number];
/** What the ONE button does: `connect` signs in at the other tool (Zoho, Salesforce, Google Calendar), `setup` opens its steps, `change` opens it again, `reconnect` opens it to fix what stopped. */
export type ToolAction = "setup" | "change" | "reconnect" | "connect";
export type OauthTool = OauthCrm | "google_calendar";

export type Tool = {
  id: string;
  group: Group;
  /** The key of its mark (lib/connectors/tool-marks.ts). */
  mark: string;
  /** The dictionary word for the name (`cx.t.<nameKey>`), or null when `label` (the API's own English label of a results connector) is the name. */
  nameKey: string | null;
  label: string | null;
  state: ToolState;
  /** a RESULT tool that is connected but paused (by the owner or our support): nothing is sent until it is resumed, so its row never says "Sending" (console walk, 21 Dec 2026) */
  paused?: boolean;
  /** Leads in the last 7 days (lead sources only). */
  received7d: number | null;
  lastAt: string | null;
  reason: Reason | null;
  /** The API's own plain sentence for what is wrong (lead cards), shown as it is. */
  problemText: string | null;
  /** The one fact line when there is no count to show: `cx.f.<factKey>`. */
  factKey: string;
  /** True = the new step screen `connect/<id>` exists; false = it opens the old page. */
  steps: boolean;
  action: ToolAction;
  /** Where the row goes (relative to the workspace address), unless the button signs in (`oauth`). */
  href: string;
  /** Set = the one button starts the sign-in at that tool instead of opening a page. */
  oauth: OauthTool | null;
  /** The one choice the sign-in may carry (the API's `oauth.variants`: HubSpot `eu`, Salesforce `sandbox`): one small tick beside the button. */
  variants: string[];
  /** True = behind "More tools". */
  more: boolean;
  /** The key of a short phrase after the name that says which JOB this row is, where one tool has two (a sheet leads come in from, a sheet results are saved into); absent otherwise. */
  job?: string;
  /** a LEAD source's card kind (the panel opens that card or its step screen); absent for every other tool */
  kind?: CardKind;
  /** a RESULT tool's connector type (the panel opens that card); absent for every other tool */
  type?: string;
  /** A result tool that ALSO brings new leads in (it can pull): drawn under "Get leads from" from the same card; null/absent for every other row. */
  pull?: { on: boolean; lastAt: string | null } | null;
  /** True = in the collapsed "More options (for technical users)" fold at the bottom: a tool that connects other systems by an address (a web address for Zapier, Make or your own server; an address to forward e-mails to). */
  technical: boolean;
};

/** The places most shops start with, in this order, and the step screens that exist today. */
export const LEAD_FIRST: Record<string, string> = { sheets: "sheet", website: "form", meta: "facebook", whatsapp: "whatsapp" };
export const STEP_TOOLS = ["sheet", "form", "facebook", "whatsapp"] as const;
/** Every lead source the page may show: its card kind, the row's id and name word. The first four are the favourites; the rest are behind "More tools" and open their card on the old page. */
const LEAD_KINDS: { kind: CardKind; id: string; nameKey: string; mark: string }[] = [
  { kind: "sheets", id: "sheet", nameKey: "sheet", mark: "sheets" },
  { kind: "website", id: "form", nameKey: "form", mark: "website" },
  { kind: "meta", id: "facebook", nameKey: "facebook", mark: "meta" },
  { kind: "whatsapp", id: "whatsapp", nameKey: "whatsapp", mark: "whatsapp" },
  { kind: "google_ads", id: "google_ads", nameKey: "google_ads", mark: "google_ads" },
  { kind: "indiamart", id: "indiamart", nameKey: "indiamart", mark: "indiamart" },
  { kind: "email_forward", id: "portals", nameKey: "portals", mark: "email_forward" },
  { kind: "files", id: "files", nameKey: "files", mark: "files" },
  { kind: "missed_calls", id: "missed_calls", nameKey: "missed_calls", mark: "missed_calls" },
  { kind: "click_to_whatsapp", id: "click_whatsapp", nameKey: "click_whatsapp", mark: "click_to_whatsapp" },
];

/** Lead sources that are set up by an ADDRESS the shop pastes into another system (JustDial and the portals forward their e-mails to it): in the technical fold. */
const TECHNICAL_KINDS: readonly CardKind[] = ["email_forward"];

const reasonOfFix = (fix: CardAction | undefined): Reason => (fix === "oauth" ? "signin_again" : fix === "paste_key" ? "key_rejected" : fix === "copy_address" || fix === "copy_snippet" ? "address_changed" : fix === "resume" ? "paused" : "other");

function leadState(c: LeadCard): ToolState {
  if (c.state === "needs_attention" || c.status === "needs_attention" || c.state === "paused") return "needs_attention";
  if (c.status === "connected" || c.state === "connected" || c.state === "waiting") return "connected";
  return "not_connected";
}
const reasonOfLead = (c: LeadCard): Reason | null => (leadState(c) !== "needs_attention" ? null : c.state === "paused" ? "paused" : reasonOfFix(c.problem?.fix));
const shown = (c: LeadCard): boolean => c.available && c.status !== "coming_soon";

/** The lead sources: one row each for every available place; the four first places are shown, the others are behind "More tools". */
export function leadTools(cards: readonly LeadCard[]): Tool[] {
  const out: Tool[] = [];
  for (const k of LEAD_KINDS) {
    const c = cards.find((x) => x.kind === k.kind);
    if (!c || !shown(c)) continue;
    const state = leadState(c);
    const step = k.kind in LEAD_FIRST;
    out.push({
      id: k.id,
      group: "in",
      mark: k.mark,
      nameKey: k.nameKey,
      label: null,
      state,
      received7d: state === "connected" ? c.received7d : null,
      lastAt: c.lastReceivedAt,
      reason: reasonOfLead(c),
      problemText: state === "needs_attention" ? (c.problem?.message ?? null) : null,
      factKey: `${k.id}.none`,
      ...(k.id === "sheet" ? { job: "sheet.in" } : {}),
      kind: k.kind,
      steps: step,
      action: state === "connected" ? "change" : state === "needs_attention" ? "reconnect" : "setup",
      href: `/lead-sources?tool=${k.mark === "sheets" ? "google_sheets" : k.mark}`,
      oauth: null,
      variants: [],
      more: !step && !TECHNICAL_KINDS.includes(k.kind),
      technical: TECHNICAL_KINDS.includes(k.kind),
    });
  }
  return out;
}

/** The results connectors the first slots are kept for (the API's own `type` words); every other one is behind "More tools". Webhooks are not a tool of a shop screen. */
export const RESULT_FIRST = ["google_sheets", "hubspot", "zoho_crm", "pipedrive"] as const;
const NOT_A_SHOP_TOOL = ["webhook", "web_address"];
function resultState(c: ResultCard): ToolState {
  if (c.state === "connected") return c.connection?.failing ? "needs_attention" : "connected";
  return "not_connected";
}
const reasonOfResult = (c: ResultCard): Reason | null => {
  if (resultState(c) !== "needs_attention") return null;
  if (c.oauthStart) return "signin_again";
  const r = c.connection?.lastTest?.reason;
  return r === "auth" || r === "rejected" || r === "no_secret" || r === "config" ? "key_rejected" : r === "timeout" || r === "server" || r === "rate_limited" ? "slow" : "other";
};
export function resultTools(page: ConnectorsPage | null): Tool[] {
  if (!page || !page.available || page.items.length === 0) return [];
  const usable = page.items.filter((c) => c.state !== "needs_setup" && !NOT_A_SHOP_TOOL.includes(c.type)); // `needs_setup` = we have not registered with that tool yet: nothing to press, so nothing is drawn
  const rank = (type: string): number => {
    const i = (RESULT_FIRST as readonly string[]).indexOf(type);
    return i < 0 ? RESULT_FIRST.length : i;
  };
  return usable
    .map((c, order) => ({ c, order }))
    .sort((a, b) => rank(a.c.type) - rank(b.c.type) || a.order - b.order)
    .map(({ c }): Tool => {
      const state = resultState(c);
      const oauth = c.oauthStart ? crmOf(c.type) : null;
      return {
        id: `out-${c.type}`,
        group: "out",
        mark: c.type,
        // ONE tool with two jobs (owner, 5 Dec 2026): the sheet results are saved into is the same "Google Sheet" with the same mark as the sheet leads come in from, told apart by a plain phrase
        nameKey: c.type === "google_sheets" ? "sheet" : null,
        label: c.type === "google_sheets" ? null : c.label,
        ...(c.type === "google_sheets" ? { job: "sheet.out" } : {}),
        type: c.type,
        state,
        ...(state === "connected" && c.connection?.active === false ? { paused: true } : {}),
        received7d: null,
        lastAt: c.connection?.lastDeliveredAt ?? null,
        reason: reasonOfResult(c),
        problemText: null,
        factKey: c.type === "google_sheets" ? "sheet.out" : "out.none",
        steps: false,
        action: oauth && state !== "connected" ? "connect" : state === "connected" ? "change" : state === "needs_attention" ? "reconnect" : "setup",
        href: `/lead-sources?tool=${c.type}`,
        oauth: oauth && state !== "connected" ? oauth : null,
        variants: oauth && state !== "connected" ? c.oauthVariants.filter((v) => v !== "my_domain") : [], // ("my_domain" needs an address typed: it is only on the card's Advanced line)
        more: !(RESULT_FIRST as readonly string[]).includes(c.type),
        technical: false,
      };
    });
}

/** The calendars: Google Calendar (its own status) first, then Calendly and Cal.com one row each (Outlook is not offered). */
export function calendarTools(page: CalendarsPage | null, google: CalendarStatus | null = null): Tool[] {
  const out: Tool[] = [];
  if (google && google.configured) {
    const state: ToolState = google.status === "connected" ? "connected" : google.status === "needs_reconnect" ? "needs_attention" : "not_connected";
    out.push({
      id: "google_calendar",
      group: "cal",
      mark: "google_calendar",
      nameKey: "google_calendar",
      label: null,
      state,
      received7d: null,
      lastAt: google.lastSyncedAt,
      reason: state === "needs_attention" ? "signin_again" : null,
      problemText: null,
      factKey: "google_calendar.none",
      steps: false,
      action: state === "connected" ? "change" : "connect",
      href: "/lead-sources?tool=google_calendar",
      oauth: state === "connected" ? null : "google_calendar",
      variants: [],
      more: false,
      technical: false,
    });
  }
  for (const kind of ["calendly", "calcom"] as const) {
    const c = page?.items.find((x) => x.kind === kind);
    if (!c || c.state === "needs_setup") continue;
    const on = c.state === "connected";
    const state: ToolState = on && c.health !== "ok" ? "needs_attention" : on ? "connected" : "not_connected";
    out.push({
      id: kind,
      group: "cal",
      mark: kind,
      nameKey: kind,
      label: null,
      state,
      received7d: null,
      lastAt: c.lastEventAt ?? c.lastSyncedAt,
      reason: state === "needs_attention" ? (c.health === "needs_reconnect" ? "signin_again" : "other") : null,
      problemText: null,
      factKey: "booking.none",
      steps: false,
      action: state === "connected" ? "change" : state === "needs_attention" ? "reconnect" : "setup",
      href: `/lead-sources?tool=${kind}`, // (their own card opens in the side panel)
      oauth: null,
      variants: [],
      more: true,
      technical: false,
    });
  }
  return out;
}

/**
 * "Send results to a web address" (Zapier, Make, n8n, Pabbly, your own server): one row in the technical fold, only where the Developers pages are on and the API has web addresses (`webhooks`: the number of addresses, or null when it has none).
 * It opens the Developers page where the address is made; nothing about it is explained here.
 */
export function webTools(webhooks: { count: number } | null): Tool[] {
  if (!webhooks) return [];
  const on = webhooks.count > 0;
  return [
    {
      id: "out-web_address",
      group: "out",
      mark: "web_address",
      nameKey: "web_address",
      label: null,
      state: on ? "connected" : "not_connected",
      received7d: null,
      lastAt: null,
      reason: null,
      problemText: null,
      factKey: "web_address.none",
      steps: false,
      action: on ? "change" : "setup",
      href: "/developers?tab=hooks",
      oauth: null,
      variants: [],
      more: false,
      technical: true,
    },
  ];
}

/**
 * A CRM that works in BOTH directions (owner, 5 Dec 2026): a result tool whose card says `can_pull` (Zoho today) is ALSO a place leads come from. This is a second ROW of the SAME card (no second state): connected, it says whether new leads are being brought in and when
 * they were last read, and its button opens the same card (the pull switch is there); not connected, its button is the same single sign-in as the "Send results to" row. A CRM that cannot pull (HubSpot, Pipedrive: C1's pull is Zoho's only) has no row here.
 */
export function pullTools(page: ConnectorsPage | null): Tool[] {
  if (!page || !page.available) return [];
  return page.items
    .filter((c) => c.canPull && c.state !== "needs_setup" && !NOT_A_SHOP_TOOL.includes(c.type))
    .map((c): Tool => {
      const state = resultState(c);
      const oauth = c.oauthStart ? crmOf(c.type) : null;
      const pull = c.connection?.pull ?? null;
      return {
        id: `in-${c.type}`,
        group: "in",
        mark: c.type,
        nameKey: null,
        label: c.label,
        state,
        received7d: null,
        lastAt: pull?.lastAt ?? null,
        pull: state === "connected" ? { on: pull?.on === true, lastAt: pull?.lastAt ?? null } : null,
        type: c.type,
        reason: reasonOfResult(c),
        problemText: null,
        factKey: "pull.none",
        steps: false,
        action: oauth && state !== "connected" ? "connect" : state === "connected" ? "change" : state === "needs_attention" ? "reconnect" : "setup",
        href: `/lead-sources?tool=${c.type}`,
        oauth: oauth && state !== "connected" ? oauth : null,
        variants: oauth && state !== "connected" ? c.oauthVariants.filter((v) => v !== "my_domain") : [],
        more: false,
        technical: false,
      };
    });
}

export type Sections = { group: Group; tools: Tool[] }[];
const whatsappSetupTool = (): Tool => ({ id: "whatsapp", group: "in", mark: "whatsapp", nameKey: "whatsapp", label: null, state: "not_connected", received7d: null, lastAt: null, reason: null, problemText: null, factKey: "whatsapp.none", kind: "whatsapp", steps: true, action: "setup", href: "/lead-sources?tool=whatsapp", oauth: null, variants: [], more: false, technical: false });
/** The page's three sections in this order; a section with no tool is left out. */
export function sections(parts: { leads: readonly LeadCard[] | null; results: ConnectorsPage | null; calendars: CalendarsPage | null; google?: CalendarStatus | null; webhooks?: { count: number } | null; /** Owner and Admin's page: the WhatsApp number's setup lives in the WhatsApp row's panel, so that row is there even when WhatsApp is not a lead source here */ whatsappSetup?: boolean }): Sections {
  const lead = parts.leads ? leadTools(parts.leads) : [];
  if (parts.whatsappSetup && !lead.some((x) => x.id === "whatsapp")) lead.push(whatsappSetupTool());
  const all: Sections = [
    { group: "in", tools: [...lead, ...pullTools(parts.results)] },
    { group: "out", tools: [...resultTools(parts.results), ...webTools(parts.webhooks ?? null)] },
    { group: "cal", tools: calendarTools(parts.calendars, parts.google ?? null) },
  ];
  return all.filter((s) => s.tools.length > 0);
}

// ---- ONE ROW FOR EACH TOOL (owner, 7 Dec 2026: "why are there 2?") -------------------------------------------------------------------------------------------------------------------------------------------
/** What the tool IS (not which way it works). */
export type RowGroup = "crm" | "sheets" | "sources" | "cal";
/** The order of the ONE list (owner, 23 Dec 2026): these first, then the rest as the APIs give them. `email_forward` is JustDial, Sulekha and the other portals: in the technical fold until it is connected. */
export const ROW_ORDER: readonly string[] = ["whatsapp", "website", "google_sheets", "email_forward", "hubspot", "zoho_crm", "pipedrive"];
/** One job of a tool: bring leads IN, or send results OUT (a calendar has one job, drawn as an `out` chip). */
export type Chip = { kind: "in" | "out"; tool: Tool };
/**
 * A tool as the shop sees it: ONE row with its mark and name and one small chip for each job it does ("Leads in: Connected", "Results out: Not connected"), and ONE button. The chips are the tools above (nothing is read twice): a tool that works both ways (Google Sheets, a CRM
 * that can pull) is the merge of its lead tool and its result tool.
 */
export type Row = { id: string; group: RowGroup; mark: string; nameKey: string | null; label: string | null; chips: Chip[]; more: boolean; technical: boolean };
/** The key two jobs of one tool share: the lead sheet ("sheets") and the results sheet ("google_sheets") are one Google Sheet. */
const SAME_TOOL: Record<string, string> = { sheets: "google_sheets", google_sheets: "google_sheets" };
const keyOf = (tool: Tool): string => SAME_TOOL[tool.mark] ?? tool.mark;
export function rowsOf(all: Sections): Row[] {
  const rows = new Map<string, Row>();
  for (const s of all) {
    for (const tool of s.tools) {
      const kind: Chip["kind"] = s.group === "in" ? "in" : "out";
      const key = s.group === "cal" ? tool.id : keyOf(tool);
      const have = rows.get(key);
      if (have) {
        have.chips.push({ kind, tool });
        have.more = have.more && tool.more;
        continue;
      }
      rows.set(key, { id: key, group: "sources", mark: tool.mark, nameKey: tool.nameKey, label: tool.label, chips: [{ kind, tool }], more: tool.more, technical: tool.technical });
    }
  }
  for (const r of rows.values()) {
    // the name and the mark of the tool come from its first chip with a name of its own; a tool with a results card is a CRM or app, the Google Sheet is its own heading, a calendar is a calendar, the rest bring leads in
    const cal = r.chips.some((c) => c.tool.group === "cal");
    r.group = cal ? "cal" : keyOf({ mark: r.mark } as Tool) === "google_sheets" ? "sheets" : r.chips.some((c) => c.kind === "out") ? "crm" : "sources";
    r.chips.sort((a, b) => (a.kind === b.kind ? 0 : a.kind === "in" ? -1 : 1)); // Leads in, then Results out
  }
  const rank = (r: Row): number => (ROW_ORDER.includes(r.id) ? ROW_ORDER.indexOf(r.id) : ROW_ORDER.length);
  return [...rows.values()].sort((a, b) => rank(a) - rank(b));
}
/** The state of the whole row: a problem in one job is the row's problem; one connected job makes it connected. */
export const rowState = (r: Row): ToolState => (r.chips.some((c) => c.tool.state === "needs_attention") ? "needs_attention" : r.chips.some((c) => c.tool.state === "connected") ? "connected" : "not_connected");
/** Where a row is drawn. A connected or stopped tool is always in the open list, never inside a closed fold, so the shop sees its state at once. */
export const rowPlace = (r: Row): "main" | "more" | "technical" => (rowState(r) !== "not_connected" ? "main" : r.technical ? "technical" : r.more ? "more" : "main");
