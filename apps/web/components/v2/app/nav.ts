/**
 * The workspace menu: ONE table (workspace redesign, plan section 2.2; ported to the design-lab app in Job AC, batch C1). Visibility is a convenience only: the
 * page, the API and the database stay the gate. `test: nav.test.ts` pins this table to the plan, so a role change in a page cannot silently disagree with the menu.
 * Pure data and pure functions: no React, no request. A path is relative to /app/tenants/<id>; a path starting with /app is absolute (account level).
 */
export type Role = "owner" | "admin" | "sales" | "viewer";
export const ALL_ROLES: readonly Role[] = ["owner", "admin", "sales", "viewer"];
export const WRITERS: readonly Role[] = ["owner", "admin", "sales"];
export const ADMINS: readonly Role[] = ["owner", "admin"];

export type IconKey = "today" | "leads" | "quotes" | "orders" | "customers" | "catalogue" | "sarees" | "visits" | "outbox" | "office" | "integrations" | "report" | "settings" | "retailers" | "team" | "chats" | "fees" | "campaigns" | "sites" | "dues" | "calls" | "students" | "admissions" | "announcements" | "programmes" | "assistant" | "find" | "followups" | "trips" | "aiteam" | "train" | "phone" | "sources" | "jobs";

export type NavItem = {
  id: string;
  label: string;
  icon: IconKey;
  /** The page this item opens for a business type with `module` instead of `path` (building materials: the catalogue IS /materials), so the menu never goes through a redirect (owner rule, 6 Nov). */
  pathIf?: { module: string; path: string };
  /** "" = the workspace home. A path with "?" (a Settings section) is a link only: no page is "under" it, so it never takes the current marker from the page it opens. */
  path: string;
  /** A place on the page to go to (`#ask`: the assistant's box on Today). */
  hash?: string;
  /** The home's records tab (`?tab=`) that makes this item the current one: "" = the home with no tab. */
  tab?: string;
  /** Other home tabs (`?tab=`) that belong to this item too. */
  tabs?: readonly string[];
  /** Other paths (relative to the workspace) whose pages belong under this item: the current marker and the way back use them. */
  also?: readonly string[];
  /** A tab of the phone's bottom bar (the rest are in "More"). */
  bar?: boolean;
  /** The bar tab that holds the business type's core work (job CL, blueprint 2): in a workspace whose core tab is another item's module, that item takes this tab's place; without a business type it is itself. */
  core?: boolean;
  /** The shorter word the phone's bottom bar uses for the item ("Visits" for "Store visits"); without it the bar uses `label`. */
  short?: string;
  roles: readonly Role[];
  /**
   * The module a business type must have switched ON for this item to show (blueprint section 4; the pack's `modules`). Absent = every business type has it. Visibility is a convenience only: the page
   * (`requireModule`, lib/packs/guard.ts) answers 403 and the database refuses the work; the menu just does not offer what the business does not have.
   */
  module?: string;
  /** An item no business had before packs existed (Fees, Campaigns): it is offered only when a pack's modules include its module. With no pack at all the menu is the one the product always had. */
  packOnly?: boolean;
  /** Hidden when the business type has this module ON: Dues is the education Fees page's own ledger, so a business with `fees` is not offered it twice (jobs CO and CS). */
  unlessModule?: string;
  /** A part that exists only while its feature flag is on (night 4: Lead Desk, Ask Vijaya to do it). Offered only when the workspace's frame lists the feature; the page itself answers 404 when the flag is off. */
  feature?: string;
  /** Hidden while this feature is on (app v4: the old pretend live-call page gives way to Phone calls). */
  unlessFeature?: string;
};
export type NavGroup = { id: string; label: string; items: readonly NavItem[] };

/**
 * The menu as the design-lab app draws it: four labelled groups (Work, Your business, Your team, Connect), then, below the scrolling part, Settings. The
 * pages the old menu listed one by one are reached from the screens now: follow-ups and suggestions from Leads, the item types, price list, products and quote policy from "Prices and
 * products" (the word "Catalogue" is the saree photo catalogue since job BC), the privacy and security pages from Settings, runs and cost from Office. Each page still belongs to one item (`also`), so the marker and the way back stay right.
 * There is no "Your team" members page yet (docs-private/plans/members-and-invitations.md): "Your team" is the group of the AI team (Office).
 */
/**
 * The pages that exist only in the design-system-v6 menu (DESIGN_V6, owner 13 Nov 2026): the assistant's own page (tabs Knowledge, Voice & tone, Rules, Practice, Go live) and Billing. They are in no older menu or tab row, so they are kept out of NAV (whose shape the older menus pin) and added
 * where a page is looked up (`PAGES`, `itemFor`).
 */
export const V6_PAGES: readonly NavItem[] = [
  { id: "myassistant", label: "My assistant", icon: "assistant", path: "/my-assistant", roles: ADMINS },
  // IA step 2 (owner, 27 Nov 2026): how the calls went. The first tab of the Performance row; This week stays its second tab (Reports stays reachable)
  { id: "performance", label: "Performance", icon: "report", path: "/performance", module: "reports", roles: WRITERS },
  { id: "usage", label: "Usage", icon: "report", path: "/usage", feature: "usage", roles: ADMINS }, // what the AI and the team used; always offered to owner and admin while USAGE_SCREENS is on, also under free early access (the Billing row below hides then)
  { id: "billing", label: "Billing", icon: "dues", path: "/billing", also: ["/plans"], roles: ADMINS, unlessFeature: "early_access" }, // free early access (EARLY_ACCESS=1): the row is not offered; the page says so
  // JOBS (planner, 19 Nov): "What you sell" takes the place of Catalogue in the menu; its page is offered by the feature "jobs" (the page itself answers 404 while the flag is off). Every member reads it, Owner and Admin change it.
  { id: "sell", label: "What you sell", icon: "catalogue", path: "/what-you-sell", feature: "jobs", roles: ALL_ROLES },
];
export const NAV: readonly NavGroup[] = [
  {
    id: "work",
    label: "Work",
    items: [
      { id: "today", label: "Today", icon: "today", path: "", tab: "", also: ["/start", "/lead-setup", "/demo-video"], bar: true, roles: ALL_ROLES }, // the demo video (DEMO_VIDEO, demo workspaces only) is a story on Today
      // sidebar v2 (owner, 5 Nov): "Talk to assistant" is the assistant's box on Today (its own place, `#ask`), not a page of its own
      { id: "assistant", label: "Talk to assistant", icon: "assistant", path: "/talk", roles: ALL_ROLES }, // its own page (owner rule, 6 Nov: every menu item opens its own page)
      // sidebar v2: the call that is going on ("● 1 live"): the Office's live page, the last tab of Calls
      { id: "live", label: "Live calls", icon: "calls", path: "/office/live", module: "office", unlessFeature: "app_v4", roles: WRITERS },
      // app v4 part 4: the assistant's phone calls, live first, then finished (GET /calls); each opens its own page. Only while APP_V4 is on (the feature `app_v4`); the first tab of Calls then
      { id: "phonecalls", label: "Phone calls", icon: "calls", path: "/calls", feature: "app_v4", roles: WRITERS },
      // sidebar v2: a builder's merchant's delivery trips (the construction pack's own page)
      { id: "trips", label: "Trips", icon: "trips", path: "/orders/trips", module: "deliveries", packOnly: true, roles: WRITERS },
      { id: "leads", label: "Leads", icon: "leads", path: "/review", tabs: ["leads"], also: ["/leads", "/suggestions", "/requirements"], bar: true, module: "enquiries", unlessModule: "lead_desk", roles: ALL_ROLES },
      // job DQ part 0: the follow-ups were reached from Leads; they are the first part of Calls now
      { id: "followups", label: "Follow-ups", icon: "calls", path: "/followups", module: "enquiries", roles: ALL_ROLES },
      { id: "quotes", label: "Quotes", icon: "quotes", path: "/quotes", also: ["/enquiries"], bar: true, core: true, module: "quotes", roles: WRITERS },
      { id: "visits", label: "Store visits", short: "Visits", icon: "visits", path: "/visits", bar: true, module: "visits", roles: ALL_ROLES },
      // job CL: the fee page of the education business type (blueprint 2, the phone's core tab); only a pack whose modules include "fees" offers it
      { id: "fees", label: "Fees", icon: "fees", path: "/fees", module: "fees", packOnly: true, roles: WRITERS },
      // job CS: the school's own pages (module `programmes`): the students (the minimum record), the admissions board and the messages to parents
      { id: "students", label: "Students", icon: "students", path: "/students", module: "programmes", packOnly: true, roles: WRITERS },
      { id: "admissions", label: "Admission board", icon: "admissions", path: "/admissions", module: "programmes", packOnly: true, roles: WRITERS },
      { id: "announcements", label: "Announcements", icon: "announcements", path: "/announcements", also: ["/marks"], module: "programmes", packOnly: true, roles: WRITERS },
      { id: "orders", label: "Orders", icon: "orders", path: "/orders", module: "orders", roles: WRITERS },
      // job CL: reminder campaigns (construction dues, education fees); the screens come with the campaign jobs
      { id: "campaigns", label: "Payment reminders", icon: "campaigns", path: "/campaigns", module: "campaigns", packOnly: true, roles: ADMINS },
      // job CQ: the people a money reminder did not reach, who have not paid
      { id: "calllist", label: "Call list", icon: "calls", path: "/call-list", module: "campaigns", packOnly: true, roles: WRITERS },
      { id: "outbox", label: "Outbox", icon: "outbox", path: "/outbox", roles: WRITERS },
      // job CC: the customer chat inbox (WhatsApp)
      { id: "chats", label: "Customer chats", short: "Inbox", icon: "chats", path: "/chats", module: "inbox", roles: WRITERS },
      // the WhatsApp message templates, a tab of Chats (owner, 16 Nov: moved out of the WhatsApp connection page)
      { id: "templates", label: "Templates", icon: "chats", path: "/chats/templates", module: "inbox", roles: ADMINS },
      { id: "report", label: "This week", icon: "report", path: "/report", module: "reports", roles: ADMINS },
      { id: "customers", label: "Customers", short: "Contacts", icon: "customers", path: "", tab: "companies", tabs: ["companies", "contacts"], also: ["/companies", "/contacts", "/customers"], module: "contacts", roles: ALL_ROLES },
      // job CO: a customer's delivery sites, and what customers owe (the shared ledger, ADR 0086); only a pack with the module offers them
      // app v4 part 5: Customers > Map, where the customers are (a list of real places); only while APP_V4 is on
      { id: "map", label: "Map", icon: "customers", path: "/map", feature: "app_v4", roles: ALL_ROLES },
      // app v4 part 8: Overview > Everything it did, one timeline of what the assistant did (the Owner's and Admin's); only while APP_V4 is on
      { id: "everything", label: "Everything it did", icon: "report", path: "/everything", feature: "app_v4", roles: ADMINS },
      { id: "sites", label: "Sites", icon: "sites", path: "/sites", module: "sites", packOnly: true, roles: ALL_ROLES },
      // app v4 part 6: Sales > Money, what customers owe (the ledger's own sums) with Remind (a draft for the owner's OK); only while APP_V4 is on, and where the business type has the ledger (module dues), not a school
      { id: "money", label: "Money", icon: "dues", path: "/money", module: "dues", unlessModule: "fees", feature: "app_v4", packOnly: true, roles: WRITERS },
      { id: "dues", label: "Dues", icon: "dues", path: "/dues", module: "dues", unlessModule: "fees", packOnly: true, roles: WRITERS },
      // the Lead Finder (job lead-finder part D, ADR 0119): new businesses that may buy (made-up ones in a demo, Google Maps in the Owner Test workspace only), the Researcher's decision and the practice call. It replaced job CC's
      // map search (one place, not two). The tab says "Find customers" for a business and "Find organisations" for a school (owner, 18 Nov 2026: the Lead Finder is on every plan, so its tab is in the row, not under More); the frame drops the module when the API says the Lead Finder is not available here (app/app/frame-data.ts)
      { id: "retailers", label: "Find retailers", icon: "retailers", path: "/retailers", module: "lead_finder", roles: WRITERS },
      // night 4 (jobs DR, DS): Lead Desk, the core for every business, and "Ask Vijaya to do it". Each exists only while its feature flag is on (lib/screens/features.ts); they are tabs of Customers, Calls and Reports
      { id: "leaddesk", label: "Leads", icon: "leads", path: "/lead-desk", feature: "leads", roles: ALL_ROLES },
      // ONE tab for both pages (the list page and the one-person form): a second tab entry costs about 30 bytes in a shared chunk of nine pages that have no room left; the pages tell themselves apart by their headings and a link to each other (owner, 2 Dec 2026)
      { id: "import", label: "Add leads", icon: "customers", path: "/import", also: ["/add-lead"], feature: "leads", roles: WRITERS },
      { id: "outreach", label: "Campaigns", icon: "campaigns", path: "/outreach", feature: "outreach", unlessFeature: "jobs", roles: WRITERS },
      // JOBS on: the Campaigns page is reached with ?all=1 (the plain address opens the AI Team, where a campaign is a job): the Campaigns row of the side menu stays visible (owner, 27 Nov 2026)
      { id: "outreachall", label: "Campaigns", icon: "campaigns", path: "/outreach?all=1", also: ["/outreach", "/outreach/new", "/outreach/batches", "/campaigns"], feature: "campaigns_all", roles: WRITERS },
      // 17 Nov (owner): the standing rules and the calling hours are a tab of their own, apart from the one-off campaigns
      { id: "outreachrules", label: "Rules", icon: "campaigns", path: "/outreach/rules", feature: "outreach", unlessFeature: "jobs", roles: WRITERS },
      // campaigns S4 (17 Nov, behind OFFER_SCREENS): who said yes to offers; under More on the Campaigns row
      { id: "jobs", label: "Work", icon: "jobs", path: "/jobs", also: ["/do-not-call"], feature: "jobs", roles: ALL_ROLES },
      // AI employees (owner, 26 Nov 2026): while EMPLOYEES is on the AI Team row opens the list of employees; the jobs page stays under it
      { id: "employees", label: "AI employees", icon: "jobs", path: "/employees", feature: "employees", roles: ALL_ROLES },
      { id: "offerconsent", label: "Who wants offers", icon: "campaigns", path: "/marketing-consent", feature: "offers", roles: WRITERS },
      { id: "tasks", label: "Tasks", icon: "calls", path: "/tasks", feature: "tasks", roles: ALL_ROLES },
      { id: "leadreport", label: "Analytics", icon: "report", path: "/lead-report", feature: "outreach", roles: ADMINS },
    ],
  },
  {
    id: "business",
    label: "Business",
    items: [
      // the saree photo catalogue (job BC): every member reads it, Owner and Admin keep it. On the phone it lives in "More": the bar is full at five tabs and these are tabs for what needs a person today
      { id: "sarees", label: "Products", icon: "sarees", path: "/catalogue", pathIf: { module: "materials", path: "/materials" }, also: ["/materials"], module: "catalogue", roles: ALL_ROLES },
      { id: "catalogue", label: "Price lists", icon: "catalogue", path: "/price-list", also: ["/item-types", "/products", "/quote-policy"], module: "quotes", roles: WRITERS },
      // job CS: the institution, its programmes, classes and sections
      { id: "programmes", label: "Programmes", icon: "programmes", path: "/programmes", module: "programmes", packOnly: true, roles: WRITERS },
    ],
  },
  {
    id: "team",
    label: "Your team",
    items: [
      // job CC: the people in the business, with their owls; everyone sees who is on the team, the Owner and Admin manage it
      { id: "team", label: "Team", icon: "team", path: "/team", roles: ALL_ROLES },
      // JOBS on: "Office" / "AI team" is the Jobs page (planner, 19 Nov); the address still opens, and goes there (lib/jobs/redirect.ts)
      { id: "office", label: "Office", icon: "office", path: "/ai-team", also: ["/office", "/agents"], bar: true, module: "office", unlessFeature: "jobs", roles: ALL_ROLES },
      // sidebar v2: how the assistant talks (Settings > AI assistant, the Owner's) and the number it calls from (its own page; "not set up yet" until telephony exists; the WhatsApp number is Integrations > WhatsApp)
      { id: "train", label: "Train how it talks", icon: "train", path: "/ai-team/training", roles: ["owner"] },
      { id: "phone", label: "Phone number", icon: "phone", path: "/phone-number", roles: ADMINS },
    ],
  },
  {
    id: "connect",
    label: "Connect",
    items: [
      { id: "integrations", label: "Integrations", icon: "integrations", path: "/integrations", module: "integrations", roles: ADMINS },
      // Instant leads, Activity and Queue (C1's instant-leads.md): what arrived by itself and the calls still to be made; they exist only while INSTANT_LEADS_SCREENS is on
      { id: "instant-activity", label: "Activity", icon: "integrations", path: "/instant-leads", feature: "instant_leads", roles: WRITERS },
      { id: "instant-queue", label: "Queue", icon: "calls", path: "/instant-leads/queue", feature: "instant_leads", roles: WRITERS },
      // night 4: where leads arrive from (Meta, IndiaMART, portals, the website form, a sheet, a webhook); a tab of Settings
      { id: "lead-sources", label: "Sources", icon: "integrations", path: "/lead-sources", feature: "leads", roles: ADMINS },
      // 25 Nov 2026 (docs/contracts/crm-push.md): results into the business's own CRM or sheet (HubSpot, LeadSquared, Google Sheets ...); exists only while CRM_PUSH_SCREENS is on
      // Developers (owner, 27 Nov 2026, app-structure step 1): the keys, webhooks and activity page lives at the foot of the side menu; offered while its screens are on
      { id: "developers", label: "Developers", icon: "integrations", path: "/developers", feature: "developers", roles: ADMINS },
      { id: "connectors", label: "Connectors", icon: "integrations", path: "/connectors", feature: "connectors", roles: ADMINS },
    ],
  },
];

/** Below the scrolling part of the menu: Settings (its tabs hold the business and plan, the members, language and look, security and privacy). */
export const FOOT: readonly NavItem[] = [
  { id: "settings", label: "Settings", icon: "settings", path: "/settings", also: ["/plans", "/privacy", "/suppression", "/assistant-work-preview"], roles: ALL_ROLES }, // the assistant-work preview (flag-only, mock) sits under Settings, next to Activity
];

export type VisibleGroup = { id: string; label: string; items: NavItem[] };

/**
 * THE MENU, sidebar v2 (owner-approved design, 5 Nov 2026; job-sidebar-v2.md): five groups, each with its heading and each one can be folded: OVERVIEW (Today, Reports, Talk to assistant), SELL (Leads, Find customers, Calls, Chats,
 * Follow-ups, Visits), BUSINESS (what the business type has: Catalogue, Quotes, Orders for sarees; Materials, Quotes, Trips, Dues for building materials; Admissions, Students, Fees, Notices for a school),
 * AI TEAM (My AI team, Train how it talks, Phone number) and SETUP (Lead sources, Settings). Each row is a group of the pages above (shown as tabs when it has more than one, components/v2/app/GroupTabs.tsx), so no page and no address
 * is lost: a page that the business type or the role does not have is simply not a tab, and a row with no page at all is not in the menu (that is how BUSINESS follows the business type). `members` are NAV item ids in the order of
 * the tabs; the first one the person is offered is where the row goes. Row ids are `m-<id>` (their words are `nav.item.m-<id>`); `count` names the number the row shows (C1's nav-counts, components/v2/app/nav-badges.ts);
 * `labelOf` = a page whose business-type word wins when the business type has one (Visits: "Campus visits" for a school; Catalogue: "Materials", "Programmes").
 */
export type MenuGroupId = "overview" | "sell" | "business" | "aiteam" | "setup" | "v4" | "d-overview" | "d-customers" | "d-sales" | "d-grow" | "d-team" | "d-last" | "d-main" | "d-results" | "d-calling" | "d-setup";
export type CountKey = "today" | "leads" | "calls" | "chats" | "followups" | "visits" | "quotes" | "aiteam" | "finder";
export type MenuId = "today" | "assistant" | "everything" | "map" | "money" | "leads" | "find" | "calls" | "chats" | "followups" | "visits" | "catalogue" | "quotes" | "orders" | "trips" | "dues" | "admissions" | "students" | "fees" | "notices" | "reports" | "aiteam" | "train" | "phone" | "sources" | "settings";
export type MenuEntry = { id: MenuId; group: MenuGroupId; label: string; icon: IconKey; members: readonly string[]; /** A tab of the phone's bottom bar (the rest are in "More"). */ bar?: boolean; count?: CountKey; labelOf?: string };
export const MENU_GROUPS: readonly { id: MenuGroupId; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "sell", label: "Sell" },
  { id: "business", label: "Business" },
  { id: "aiteam", label: "AI team" },
  { id: "setup", label: "Setup" },
];
export const MENU: readonly MenuEntry[] = [
  { id: "today", group: "overview", label: "Today", icon: "today", members: ["today", "jobs", "employees"], bar: true, count: "today" },
  // Reports sits under Today (owner's review, 5 Nov)
  { id: "reports", group: "overview", label: "Reports", icon: "report", members: ["report", "leadreport"] },
  { id: "everything", group: "overview", label: "Everything it did", icon: "report", members: ["everything"] },
  { id: "assistant", group: "overview", label: "Talk to assistant", icon: "assistant", members: ["assistant"] },
  { id: "leads", group: "sell", label: "Leads", icon: "leads", members: ["leaddesk", "leads", "customers", "import", "sites"], bar: true, count: "leads" },
  { id: "find", group: "sell", label: "Find customers", icon: "find", members: ["retailers"] },
  { id: "calls", group: "sell", label: "Calls", icon: "calls", members: ["phonecalls", "outreach", "outreachall", "outreachrules", "offerconsent", "calllist", "campaigns", "tasks", "live"], bar: true, count: "calls" },
  { id: "chats", group: "sell", label: "Chats", icon: "chats", members: ["chats", "outbox", "templates"], bar: true, count: "chats" },
  { id: "followups", group: "sell", label: "Follow-ups", icon: "followups", members: ["followups"], count: "followups" },
  { id: "visits", group: "sell", label: "Store visits", icon: "visits", members: ["visits"], count: "visits", labelOf: "visits" },
  { id: "map", group: "sell", label: "Map", icon: "customers", members: ["map"] },
  { id: "catalogue", group: "business", label: "Catalogue", icon: "catalogue", members: ["sarees", "catalogue", "programmes"], labelOf: "sarees" },
  { id: "quotes", group: "business", label: "Quotes", icon: "quotes", members: ["quotes"], count: "quotes" },
  { id: "orders", group: "business", label: "Orders", icon: "orders", members: ["orders"] },
  { id: "money", group: "business", label: "Money", icon: "dues", members: ["money"] },
  { id: "trips", group: "business", label: "Trips", icon: "trips", members: ["trips"] },
  { id: "dues", group: "business", label: "Dues", icon: "dues", members: ["dues"] },
  { id: "admissions", group: "business", label: "Admissions", icon: "admissions", members: ["admissions"] },
  { id: "students", group: "business", label: "Students", icon: "students", members: ["students"] },
  { id: "fees", group: "business", label: "Fees", icon: "fees", members: ["fees"] },
  { id: "notices", group: "business", label: "Notices", icon: "announcements", members: ["announcements"] },
  { id: "aiteam", group: "aiteam", label: "My AI team", icon: "aiteam", members: ["office"], count: "aiteam" },
  { id: "train", group: "aiteam", label: "Train how it talks", icon: "train", members: ["train"] },
  { id: "phone", group: "aiteam", label: "Phone number", icon: "phone", members: ["phone", "integrations"] },
  { id: "sources", group: "setup", label: "Lead sources", icon: "sources", members: ["instant-activity", "instant-queue", "lead-sources", "connectors", "developers"] },
  // Settings: the business and plan, members, language and look, security and privacy, My profile (always there for everyone); Team is its tab
  { id: "settings", group: "setup", label: "Settings", icon: "settings", members: ["settings", "team"] },
];
/** Every row of the menu (Settings is one of them now: the foot of the menu is the meters and the person). */
export const MENU_ITEMS: readonly MenuEntry[] = MENU;

const PAGES = (): readonly NavItem[] => [...NAV.flatMap((g) => g.items), ...FOOT, ...V6_PAGES];
/** The menu row a page (a NAV item id) belongs to, or null (a page no menu row holds). */
export function menuOfPage(pageId: string): MenuEntry | null {
  return MENU.find((m) => m.members.includes(pageId)) ?? null;
}
/** The id the menu draws for a row: `m-<id>`, and `settings` for Settings (the id of its own row since the first menu). */
export const menuItemId = (m: MenuEntry): string => (m.id === "settings" ? "settings" : `m-${m.id}`);

/** The pages of a menu row that this role and business type are offered, in the order of the tabs. */
export function tabsOf(menu: MenuEntry, role: Role, view?: PackFrame | null): NavItem[] {
  const pages = PAGES();
  return menu.members.flatMap((id) => pages.filter((p) => p.id === id)).filter((p) => p.roles.includes(role) && offered(p, view)).map((p) => (p.pathIf && view?.modules.includes(p.pathIf.module) ? { ...p, path: p.pathIf.path } : p));
}

/** A menu row as a NavItem (with what the row needs: its count and the page whose word wins): it goes to the first page the person is offered, and belongs to all of its pages' paths (`also`), so the marker and the way back stay right. */
export type MenuRow = NavItem & { count?: CountKey; labelOf?: string; group: MenuGroupId };
function menuRow(menu: MenuEntry, role: Role, view?: PackFrame | null): MenuRow | null {
  const tabs = tabsOf(menu, role, view);
  const first = tabs[0];
  if (!first) return null;
  return {
    id: menuItemId(menu),
    label: menu.label,
    icon: menu.icon,
    path: first.path,
    ...(first.tab !== undefined ? { tab: first.tab } : {}),
    ...(first.hash !== undefined ? { hash: first.hash } : {}),
    also: tabs.flatMap((t) => [t.path, ...(t.also ?? [])]).filter((p) => p !== "" && !p.includes("?")),
    bar: menu.bar,
    roles: ALL_ROLES,
    group: menu.group,
    ...(menu.count ? { count: menu.count } : {}),
    ...(menu.labelOf ? { labelOf: menu.labelOf } : {}),
  };
}

export type MenuGroup = { id: MenuGroupId; label: string; items: MenuRow[] };
/** The groups of the menu a role is offered, each with the rows it has; a group with no row (a school's SELL has no Find customers ... but never none) is left out. */
export function menuGroups(role: Role, view?: PackFrame | null): MenuGroup[] {
  return MENU_GROUPS.map((g) => ({ id: g.id, label: g.label, items: MENU.filter((m) => m.group === g.id).map((m) => menuRow(m, role, view)).filter((i): i is MenuRow => i !== null) })).filter((g) => g.items.length > 0);
}

/** The menu row the current page belongs to (`m-quotes`, `settings`), or null. */
export function activeMenuId(pathname: string, tab: string | null): string | null {
  const page = itemFor(pathname, tab);
  const menu = page ? menuOfPage(page.item.id) : null;
  return menu ? menuItemId(menu) : null;
}

/** The phone's bottom bar (sidebar v2): Today, Leads, Chats and Calls (then More, which holds every other row and the meters), only those the role is offered. */
export function menuBar(role: Role, view?: PackFrame | null): MenuRow[] {
  const order: readonly string[] = ["m-today", "m-leads", "m-chats", "m-calls"];
  return menuGroups(role, view)
    .flatMap((g) => g.items)
    .filter((i) => i.bar)
    .sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id));
}

/**
 * APP v4 (job-app-v4.md part 1, owner 6 Nov 2026; only while APP_V4 is on): the menu is five groups, Today, Customers, Sales, AI team and Settings. Each group is made of the menu rows above (its sections, drawn as tabs at the top of
 * the page), and each section keeps its own pages (a second row of tabs when it has more than one), so every page keeps its address: nothing moves, so nothing needs a redirect. The phone's bar is the five groups, with no "More";
 * ⌘K reaches every page. A section the role or the business type does not have is simply not a tab, and a group with none is not in the menu. Money (Sales) is the dues or fees page of the business type until part 6 brings its own.
 */
export type V4Id = "today" | "customers" | "sales" | "aiteam" | "settings";
export type V4Entry = { id: V4Id; label: string; icon: IconKey; sections: readonly MenuId[]; /** Rows that belong to the group (its menu marker) but are not a tab of it: Today's "Talk to assistant" is the orb and the composer on Today itself (owner, 6 Nov 2026). */ quiet?: readonly MenuId[]; count?: CountKey };
export const MENU_V4: readonly V4Entry[] = [
  { id: "today", label: "Today", icon: "today", sections: ["today", "reports", "everything"], quiet: ["assistant"], count: "today" },
  { id: "customers", label: "Customers", icon: "customers", sections: ["leads", "calls", "chats", "followups", "visits", "map", "find"], count: "leads" },
  { id: "sales", label: "Sales", icon: "quotes", sections: ["quotes", "orders", "money", "catalogue", "dues", "fees", "trips", "admissions", "students", "notices"], count: "quotes" },
  { id: "aiteam", label: "AI team", icon: "aiteam", sections: ["aiteam", "train", "phone"], count: "aiteam" },
  { id: "settings", label: "Settings", icon: "settings", sections: ["sources", "settings"] },
];
/** The id the menu draws for a v4 group (`v4-sales`; its word is `nav.item.v4-sales`). */
export const v4ItemId = (id: V4Id): string => `v4-${id}`;
/** The v4 group a menu row (a section) belongs to, or null. */
export function v4OfMenu(menuId: MenuId): V4Entry | null {
  return MENU_V4.find((g) => g.sections.includes(menuId) || (g.quiet ?? []).includes(menuId)) ?? null;
}
/** The sections of a v4 group this role and business type are offered, in their order (each a menu row: it goes to its own first page). */
export function v4Sections(group: V4Entry, role: Role, view?: PackFrame | null): MenuRow[] {
  return group.sections.flatMap((id) => MENU.filter((m) => m.id === id)).map((m) => menuRow(m, role, view)).filter((r): r is MenuRow => r !== null);
}
/** The v4 menu as ONE group without a heading (the five rows), in the shape the menu drawing takes; a group with no section offered is left out. */
export function menuGroupsV4(role: Role, view?: PackFrame | null): MenuGroup[] {
  const items = MENU_V4.flatMap((g): MenuRow[] => {
    const sections = v4Sections(g, role, view);
    const first = sections[0];
    if (!first) return [];
    return [
      {
        id: v4ItemId(g.id),
        label: g.label,
        icon: g.icon,
        path: first.path,
        ...(first.tab !== undefined ? { tab: first.tab } : {}),
        ...(first.hash !== undefined ? { hash: first.hash } : {}),
        also: sections.flatMap((s) => [s.path, ...(s.also ?? [])]).filter((p) => p !== "" && !p.includes("?")),
        bar: true,
        roles: ALL_ROLES,
        group: "v4",
        ...(g.count ? { count: g.count } : {}),
      },
    ];
  });
  return items.length ? [{ id: "v4", label: "", items }] : [];
}
/** The v4 group the current page belongs to (`v4-customers`), or null. */
export function activeV4Id(pathname: string, tab: string | null): string | null {
  const page = itemFor(pathname, tab);
  const menu = page ? menuOfPage(page.item.id) : null;
  const group = menu ? v4OfMenu(menu.id) : null;
  return group ? v4ItemId(group.id) : null;
}

/**
 * APP v4 on a DESKTOP (1024 px and up; owner, 7 Nov 2026, from app-Main.png): the side menu is the design's, with small group headings: Overview (Today, Reports), Customers (Leads, Chats, Calls), Sales (Quotes, Orders, Catalogue),
 * Grow (Lead Finder), Team (AI team), then Settings. A row holds its other pages as tabs inside its page (`sections`, drawn by GroupTabs): Follow-ups and Store visits under Leads; the money pages (dues, fees, trips) and a school's
 * admissions, students and notices under Orders; Train how it talks and Phone number under AI team; Lead sources under Settings. A row's word and icon are its first section's the person is offered (a school's Orders row is "Fees"); a row with
 * no section offered is not in the menu. Narrower than 1024 px nothing changes: the five groups above (menuGroupsV4) and the phone's five tabs. Every page keeps its address.
 */
export type V4dRow = { sections: readonly MenuId[]; /** Rows that belong to this row (its marker) but are not a tab of it (Today's "Talk to assistant"). */ quiet?: readonly MenuId[]; count?: CountKey; /** A row of its own: its id (`v4d-finder`), word (`nav.item.<id>`) and icon, not its first section's. */ own?: { id: string; label: string; icon: IconKey } };
export const MENU_V4D: readonly { id: MenuGroupId; label: string; rows: readonly V4dRow[] }[] = [
  { id: "d-overview", label: "Overview", rows: [{ sections: ["today"], quiet: ["assistant"], count: "today" }, { sections: ["reports", "everything"] }] },
  { id: "d-customers", label: "Customers", rows: [{ sections: ["leads", "followups", "visits", "map"], count: "leads" }, { sections: ["chats"], count: "chats" }, { sections: ["calls"], count: "calls" }] },
  { id: "d-sales", label: "Sales", rows: [{ sections: ["quotes"], count: "quotes" }, { sections: ["orders", "money", "trips", "dues", "fees", "admissions", "students", "notices"] }, { sections: ["catalogue"] }] },
  { id: "d-grow", label: "Grow", rows: [{ sections: ["find"], count: "finder", own: { id: "v4d-finder", label: "Lead Finder", icon: "find" } }] },
  { id: "d-team", label: "Team", rows: [{ sections: ["aiteam", "train", "phone"], count: "aiteam" }] },
  { id: "d-last", label: "", rows: [{ sections: ["settings", "sources"] }] },
];
/** A desktop row's id is the id of its first section the person is offered (`m-leads`), so its word is that menu row's; `members` are every menu row id that marks it as the current one. */
export type V4dItem = MenuRow & { members: readonly string[] };
export type V4dGroup = { id: MenuGroupId; label: string; items: V4dItem[] };
export function menuGroupsV4D(role: Role, view?: PackFrame | null): V4dGroup[] {
  return MENU_V4D.flatMap((g): V4dGroup[] => {
    const items = g.rows.flatMap((r): V4dItem[] => {
      const rows = r.sections.flatMap((id) => MENU.filter((m) => m.id === id)).map((m) => menuRow(m, role, view)).filter((x): x is MenuRow => x !== null);
      const first = rows[0];
      if (!first) return [];
      const { count: _count, ...rest } = first; // the row's number is its own, not its first section's
      void _count;
      return [
        {
          ...rest,
          id: r.own?.id ?? first.id,
          label: r.own?.label ?? first.label,
          icon: r.own?.icon ?? first.icon,
          also: rows.flatMap((s) => [s.path, ...(s.also ?? [])]).filter((p) => p !== "" && !p.includes("?")),
          bar: false,
          group: g.id,
          ...(r.count ? { count: r.count } : {}),
          members: [...rows.map((s) => s.id), ...(r.quiet ?? []).map((q) => `m-${q}`)],
        },
      ];
    });
    return items.length ? [{ id: g.id, label: g.label, items }] : [];
  });
}
/** The desktop row (its id) the current menu row (`m-leads`, `settings`) belongs to, or null. */
export function activeV4dId(groups: readonly V4dGroup[], activeMenu: string | null): string | null {
  if (!activeMenu) return null;
  return groups.flatMap((g) => g.items).find((i) => i.members.includes(activeMenu))?.id ?? null;
}
/** The desktop row a menu row (a section) belongs to, or null. */
export function v4dRowOf(menuId: MenuId): V4dRow | null {
  return MENU_V4D.flatMap((g) => g.rows).find((r) => r.sections.includes(menuId) || (r.quiet ?? []).includes(menuId)) ?? null;
}
/** The sections of a desktop row this role and business type are offered (each a menu row: it goes to its own first page). */
export function v4dSections(row: V4dRow, role: Role, view?: PackFrame | null): MenuRow[] {
  return row.sections.flatMap((id) => MENU.filter((m) => m.id === id)).map((m) => menuRow(m, role, view)).filter((r): r is MenuRow => r !== null);
}

/**
 * What the menu needs to know about the workspace's business type (job CL; a plain object, so the client never imports more than it draws): the modules that are ON (the API's answer), the module of the phone's
 * core tab, the words the business type changes (the `nav.*` and `pack.core_tab` keys, already in the person's language) and a few facts for a badge. With NO pack (`undefined`/`null`: not read yet, or a server that
 * has no pack routes) the menu is the one the product always had. Nothing here names a business type.
 */
export type PackFrame = {
  name: string;
  /** The accent token the pack names (`data-accent`); an unknown one draws the default look. */
  accent: string;
  /** A real owner of this kind of business has reviewed the pack; the badge says so when it is not. */
  validated: boolean;
  /** The module of the phone's core tab (Quotes, Orders & deliveries, Fees ...). */
  coreTab: string;
  modules: readonly string[];
  labels: Readonly<Record<string, string>>;
  /** The phone's bottom bar (job CU, blueprint 2): "classic" = Today, Leads, the core tab, Visits, Office (what the product always had); "core" = Today, Inbox, the core tab, Contacts, then More. Absent = classic. */
  bar?: "classic" | "core";
  /** Night 4: the parts switched ON by a feature flag (lib/screens/features.ts); an item that names a `feature` is offered only when it is in this list. Absent = none are on. */
  features?: readonly string[];
};

/** Is this item offered to a business of this type? Absent pack: everything but the items that only exist with a pack. */
export function offered(item: NavItem, view?: PackFrame | null): boolean {
  if (item.feature !== undefined && !(view?.features ?? []).includes(item.feature)) return false;
  if (item.unlessFeature !== undefined && (view?.features ?? []).includes(item.unlessFeature)) return false;
  if (!view) return !item.packOnly;
  if (item.unlessModule !== undefined && view.modules.includes(item.unlessModule)) return false;
  return item.module === undefined || view.modules.includes(item.module);
}

/** The groups (and, inside them, the items) a role is offered. A group with no visible item is hidden. */
export function visibleGroups(role: Role, view?: PackFrame | null): VisibleGroup[] {
  return NAV.map((g) => ({ id: g.id, label: g.label, items: g.items.filter((i) => i.roles.includes(role) && offered(i, view)) })).filter((g) => g.items.length > 0);
}

/** The items under the scrolling part (Settings) a role is offered. */
export function footItems(role: Role): NavItem[] {
  return FOOT.filter((i) => i.roles.includes(role));
}

/** The item that holds the core work of a business type: the first menu item of its module (Quotes for `quotes`, Orders for `orders`, Fees for `fees`). Null when no screen has that module yet. */
export function coreItem(view: PackFrame): NavItem | null {
  return NAV.flatMap((g) => g.items).find((i) => i.module === view.coreTab) ?? null;
}

/**
 * The items that are tabs of the phone's bottom bar (then "More" holds the rest), only those the role is offered. The bar is Today, Leads, the CORE tab, Visits and Office (blueprint 2: a business type's core tab,
 * Quotes / Orders & deliveries / Fees, has its place on the bar); the core tab takes the place of the Quotes slot when the business type's core module is another one, and with no business type the bar is the one the product always had.
 */
export function barItems(role: Role, view?: PackFrame | null): NavItem[] {
  const all = NAV.flatMap((g) => g.items);
  const core = view ? coreItem(view) : null;
  if (view?.bar === "core") {
    // Today, Inbox, the business type's core tab, Contacts (and More): the four tabs of blueprint 2, only those the role is offered
    const pick = (id: string) => all.find((i) => i.id === id);
    return [pick("today"), pick("chats"), core, pick("customers")].filter((i): i is NavItem => !!i && i.roles.includes(role) && offered(i, view));
  }
  return all
    .filter((i) => i.bar)
    .map((i) => (i.core && core ? core : i))
    .filter((i) => i.roles.includes(role) && offered(i, view));
}

/** Where a nav item goes, for a workspace. */
export function hrefOf(item: NavItem, tenantId: string): string {
  const hash = item.hash ? `#${item.hash}` : "";
  if (item.path.startsWith("/app")) return `${item.path}${hash}`;
  const base = `/app/tenants/${tenantId}${item.path}`;
  return `${item.tab ? `${base}?tab=${item.tab}` : base}${hash}`;
}

const TENANT_PATH = /^\/app\/tenants\/([0-9a-fA-F-]{36})(\/[^?#]*)?/;

/** `{ tenantId, rest }` for a path under a workspace, else null. `rest` is "" for the workspace home. */
export function workspaceOf(pathname: string): { tenantId: string; rest: string } | null {
  const m = TENANT_PATH.exec(pathname);
  return m ? { tenantId: m[1], rest: (m[2] ?? "").replace(/\/$/, "") } : null;
}

const under = (rest: string, path: string) => rest === path || rest.startsWith(`${path}/`);

/** The nav item a path belongs to (for the current marker and the way back), or null. */
export function itemFor(pathname: string, tab: string | null): { group: NavGroup; item: NavItem } | null {
  const all = [...NAV.flatMap((g) => g.items.map((item) => ({ group: g, item }))), ...FOOT.map((item) => ({ group: { id: "foot", label: "", items: FOOT } as NavGroup, item })), ...V6_PAGES.map((item) => ({ group: { id: "v6", label: "", items: V6_PAGES } as NavGroup, item }))];
  if (pathname === "/app/security" || pathname.startsWith("/app/security/")) return all.find((x) => x.item.id === "settings") ?? null;
  const ws = workspaceOf(pathname);
  if (!ws) return null;
  if (ws.rest === "") {
    if (!tab) return all.find((x) => x.item.id === "today") ?? null;
    return all.find((x) => x.item.tabs?.includes(tab)) ?? all.find((x) => x.item.id === "today") ?? null;
  }
  // the longest matching path wins (/followups/policy is under Leads through its own prefix; /agents is under Office)
  const hits = all
    .flatMap((x) => [x.item.path, ...(x.item.also ?? [])].filter((p) => p !== "" && !p.startsWith("/app") && !p.includes("?") && under(ws.rest, p)).map((p) => ({ x, len: p.length })))
    .sort((a, b) => b.len - a.len);
  return hits[0]?.x ?? null;
}


/**
 * DESIGN SYSTEM v6 (DESIGN_V6; owner 13 Nov 2026): the side menu is ONE short list, Today, My assistant (with its status), Calls, Chats, Leads, Campaigns, Reports, and under "Setup": Catalogue, Phone numbers, Billing. A row is made of the PAGES (nav ids above) it holds; it goes to the first page the role and
 * the business type are offered and owns the paths of all of them, so the current marker and the way back stay right. A row with no page offered is not drawn. Every page keeps its address.
 */
export type V6Row = { id: string; label: string; icon: IconKey; pages: readonly string[]; count?: CountKey; status?: "assistant"; /** While this feature is on, these pages are not tabs of the row. */ withoutWhen?: { feature: string; pages: readonly string[] }; /** The row exists only while this feature is on (JOBS: the Jobs row). */ onlyWith?: string; /** The row leaves the menu while this feature is on (JOBS: Campaigns and Rules are jobs; their other pages move under Jobs). */ hiddenWith?: string };
export const MENU_V6: readonly { id: MenuGroupId; label: string; rows: readonly V6Row[] }[] = [
  {
    id: "d-main",
    label: "",
    rows: [
      { id: "v6-today", label: "Today", icon: "today", pages: ["today", "assistant"], count: "today" },
      // JOBS (owner 19 Nov): everything the assistant does for the shop, one row of its own; there only while JOBS is on (the page is offered by the feature "jobs"). EMPLOYEES: the AI employees are its first tab.
      { id: "v6-jobs", label: "AI Team", icon: "jobs", pages: ["employees", "jobs", "offerconsent", "calllist", "tasks"], onlyWith: "jobs" },
      { id: "v6-myassistant", label: "My assistant", icon: "assistant", pages: ["myassistant", "train", "office"], status: "assistant" },
    ],
  },
  {
    // App structure, step 1 (owner, 27 Nov 2026): what came out of the calls and chats. "Conversations" is today's Chats page (its transcripts and replies; calls are under Calling); "Performance" is the Reports page (what exists: this week, lead report, everything it did).
    id: "d-results",
    label: "Results",
    rows: [
      { id: "v6-leads", label: "Leads", icon: "leads", pages: ["leaddesk", "leads", "followups", "visits", "map", "import", "sites"], count: "leads" },
      { id: "v6-chats", label: "Conversations", icon: "chats", pages: ["chats", "outbox", "templates"], count: "chats" },
      { id: "v6-reports", label: "Performance", icon: "report", pages: ["performance", "report", "everything"] },
    ],
  },
  {
    // the work the assistant does by phone: calls, campaigns, the leads that arrive from outside (sources and their numbers, tabs of ONE entry) and the Lead Finder
    id: "d-calling",
    label: "Calling",
    rows: [
      { id: "v6-calls", label: "Calls", icon: "calls", pages: ["phonecalls", "live"], count: "calls" },
      // with JOBS on, /campaigns and /outreach open the AI Team (a campaign is a job there): the row then opens the Campaigns page with ?all=1 (page `outreachall`)
      // (Payment reminders is not a tab while JOBS is on: its address opens the AI Team, where it is a job)
      { id: "v6-campaigns", label: "Campaigns", icon: "campaigns", pages: ["outreachall", "outreach", "outreachrules", "campaigns"], withoutWhen: { feature: "jobs", pages: ["campaigns"] } },
      { id: "v6-instant", label: "Instant leads", icon: "integrations", pages: ["instant-activity", "instant-queue", "lead-sources", "leadreport", "connectors"] },
      { id: "v6-find", label: "Find customers", icon: "retailers", pages: ["retailers"] },
    ],
  },
  {
    id: "d-setup",
    label: "Setup",
    rows: [
      // JOBS (planner, 19 Nov): "What you sell" replaces Catalogue in this place while JOBS is on; the old pages keep their addresses and are one tap away from it
      { id: "v6-sell", label: "What you sell", icon: "catalogue", pages: ["sell"], onlyWith: "jobs" },
      { id: "v6-catalogue", label: "Catalogue", icon: "catalogue", pages: ["sarees", "catalogue", "programmes"], hiddenWith: "jobs" },
      { id: "v6-phone", label: "Phone numbers and channels", icon: "phone", pages: ["phone", "integrations"] },
      { id: "v6-usage", label: "Usage", icon: "report", pages: ["usage"] },
      { id: "v6-billing", label: "Billing", icon: "dues", pages: ["billing"] },
      // pinned to the foot of the side menu (SideNav), after Settings
      { id: "v6-settings", label: "Settings", icon: "settings", pages: ["settings", "team"] },
      { id: "v6-developers", label: "Developers", icon: "integrations", pages: ["developers"] },
    ],
  },
];
export type V6Item = MenuRow & { members: readonly string[]; status?: "assistant" };
export type V6Group = { id: MenuGroupId; label: string; items: V6Item[] };
export function menuGroupsV6(role: Role, view?: PackFrame | null): V6Group[] {
  const pages = PAGES();
  return MENU_V6.flatMap((g): V6Group[] => {
    const items = g.rows.flatMap((r): V6Item[] => {
      const features = view?.features ?? [];
      if ((r.onlyWith && !features.includes(r.onlyWith)) || (r.hiddenWith && features.includes(r.hiddenWith))) return [];
      const gone: readonly string[] = r.withoutWhen && features.includes(r.withoutWhen.feature) ? r.withoutWhen.pages : [];
      const mine = r.pages.filter((id) => !gone.includes(id)).flatMap((id) => pages.filter((p) => p.id === id)).filter((p) => p.roles.includes(role) && offered(p, view)).map((p) => (p.pathIf && view?.modules.includes(p.pathIf.module) ? { ...p, path: p.pathIf.path } : p));
      const first = mine[0];
      if (!first) return [];
      return [
        {
          id: r.id,
          label: r.label,
          icon: r.icon,
          path: first.path,
          ...(first.tab !== undefined ? { tab: first.tab } : {}),
          ...(first.hash !== undefined ? { hash: first.hash } : {}),
          also: mine.flatMap((p) => [p.path, ...(p.also ?? [])]).filter((p) => p !== "" && !p.includes("?")),
          bar: false,
          roles: ALL_ROLES,
          group: g.id,
          ...(r.count ? { count: r.count } : {}),
          ...(r.status ? { status: r.status } : {}),
          members: mine.map((p) => p.id),
        },
      ];
    });
    return items.length ? [{ id: g.id, label: g.label, items }] : [];
  });
}
/** The pages of one v6 row, in order: the ONE row of tabs a v6 page may draw (owner, 13 Nov 2026: one tab row at most per page). */
export function v6PagesOf(item: V6Item): NavItem[] {
  const all = PAGES();
  return item.members.flatMap((id) => all.filter((p) => p.id === id)).map((p) => p);
}
/** The v6 row (its id) the page belongs to, or null. */
export function activeV6Id(groups: readonly V6Group[], pathname: string, tab: string | null): string | null {
  // Settings owns /plans in the older menus; in the v6 menu the plan picker is Billing's page
  const rest = workspaceOf(pathname)?.rest ?? "";
  if (rest === "/plans" || rest.startsWith("/plans/")) return groups.flatMap((g) => g.items).find((i) => i.id === "v6-billing")?.id ?? null;
  const page = itemFor(pathname, tab);
  if (!page) return null;
  const items = groups.flatMap((g) => g.items);
  const mine = items.find((i) => i.members.includes(page.item.id))?.id;
  if (mine) return mine;
  // the page's own entry can be switched off while another entry of the same row takes its place (JOBS on: `outreach` gives way to `outreachall`, the same address): the row is still the one
  const row = MENU_V6.flatMap((g) => g.rows).find((r) => r.pages.includes(page.item.id));
  return items.find((i) => i.id === row?.id)?.id ?? null;
}
