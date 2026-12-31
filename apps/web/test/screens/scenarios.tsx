/**
 * What the screen snapshot renders: one entry per screen under /app, with the API answers it needs. See screens.test.tsx.
 * Everything here is synthetic. The fixtures come from lib/api/*-fixtures.ts where they exist.
 */
import { parseBatchAnswer, parseHandoffs as parseOutreachHandoffs, parseItems as parseOutreachItems, parsePolicy as parseOutreachPolicy, parseReport as parseOutreachReport, parseRule as parseOutreachRule } from "@/lib/api/outreach";
import type { ReactElement } from "react";

import { readFileSync } from "node:fs";
import { join } from "node:path";

import type { PreviewChoice } from "@/lib/screens/preview";

import { ApiRequestError, parseMe } from "@/lib/api/client";
import { parseHelpList, parseHelpTicket } from "@/lib/api/help-tickets";
import type { NewVersions, VersionState } from "@/lib/api/new-versions";
import { parseNewJobSheet } from "@/lib/api/job-templates";
import { parseItemTypes } from "@/lib/api/item-types";
import { parseQuotePolicyVersions } from "@/lib/api/quote-policies";
import { parseRequest } from "@/lib/api/erasure";
import { parseStatus } from "@/lib/api/suppression";
import { parseAgentCost, parseRun } from "@/lib/api/agents";
import { parseIcpConfig, parseReviewQueuePage } from "@/lib/api/leads";
import { parseQuote, parseQuoteSummary, parseQuoteText, parseSetup } from "@/lib/api/quotes";
import { MANUAL_QUOTE_JSON, MANUAL_SUMMARY_JSON, QUOTE_JSON, SETUP_JSON, SUMMARY_JSON, TEXT_JSON } from "@/lib/api/quotes-fixtures";
import { parseOrderPage as parseOrders } from "@/lib/api/orders";
import { parsePlan } from "@/lib/api/plan";
import { parseAccountSetup } from "@/lib/api/account";
import { parseAiUsage } from "@/lib/api/ai-usage";
import { parseToday } from "@/lib/api/today";
import { agentsStatus, todayFor } from "./today-fixtures";
import { SETTINGS_JSON, STATUS_JSON } from "@/lib/api/scheduler-fixtures";
import { SETTINGS, TODAY_VISITS, parseVisitFixture, slotsJson, visitJson } from "@/lib/api/visits-fixtures";
import { parseQueuedMessage } from "@/lib/api/chat-queue";
import { QUEUED_FIXTURES } from "@/lib/api/chat-queue.fixtures";
import { parseCallRequestPage, parseOutboxPage, parseOutboxSummary } from "@/lib/api/outbox";
import { CALL_JSON, PRICE_JSON, QUIET_JSON, SENT_JSON, page as outboxPage } from "@/lib/api/outbox-fixtures";
import { parseItem, parseItemPage } from "@/lib/api/catalogue";
import { ITEM_A, ITEM_HIDDEN, SUMMARIES, itemJson, pageJson, photoJson, PHOTO_B1, summaryJson } from "@/lib/api/catalogue-fixtures";
import { TYPE_A_JSON, TYPE_B_JSON, TYPE_C_JSON } from "@/lib/api/quotes-fixtures";
import { parseEnquiry, parseRequirementView } from "@/lib/api/enquiries";
import { parseDueList, parseLeadFollowup, parsePolicyVersion, parseQuestionDraft } from "@/lib/api/followups";
import { BODY_TEXT, DRAFT_JSON, DUE_JSON, FOLLOWUP_JSON, GATE_JSON, POLICY_JSON, QUESTION_JSON, TOUCH_JSON } from "@/lib/api/followups-fixtures";
import { parseMembers, parseOrderDetail, parseOrderPage } from "@/lib/api/orders";
import { DETAIL_JSON, MEMBERS_JSON, ORDER_JSON } from "@/lib/api/orders-fixtures";
import { parsePage } from "@/lib/api/crm";
import { CLAIM, CLAIM_ACCEPTED, COMPANY, COMPANY2_JSON, COMPANY_JSON, CONTACT, CONTACT_JSON, ENQ, ENQUIRY, EVIDENCE_PAGE, LEAD, LEAD_JSON, OPPORTUNITY_JSON, PRODUCT_JSON, REQUIREMENT, REQUIREMENT_CONFIRMED, REQUIREMENT_DRAFT, TENANT, requirementJson } from "./fixtures";
import { parsePolicyStatus } from "@/lib/api/policy";
import { PACKS_DIR, defaultPackId, otherPackIds, packFields, selectableIds, workspacePack } from "@/lib/packs/pack-test-kit";
import { parseMyProfile } from "@/lib/api/me";
import { parsePackSummary } from "@/lib/api/pack";
import { parseProfile } from "@/lib/api/profile";
import { parseWorkspaceProfile } from "@/lib/api/workspace";
import { parseAccount, parseConnectConfig, parseConversationPage, parseTemplates, parseThread } from "@/lib/api/whatsapp";
import { parseItem as parseMaterialItem, parseItemList as parseMaterialItemList, parsePolicy as parseMaterialPolicy, parseQuoteDetail as parseMaterialQuoteDetail, parseQuoteList as parseMaterialQuoteList } from "@/lib/api/materials";
import { ITEM_BARE_JSON, ITEM_JSON as MATERIAL_ITEM_JSON, LIST_JSON as MATERIAL_LIST_JSON, POLICY_JSON as MATERIAL_POLICY_JSON, QUOTE_APPROVED_JSON, QUOTE_DETAIL_JSON, QUOTE_FLAGGED_JSON, QUOTE_LIST_JSON, QUOTE as MATERIAL_QUOTE } from "@/lib/api/materials-fixtures";
import { parseSite, parseSiteList } from "@/lib/api/sites";
import { parseCallList, parseCampaignList, parseDetail, parsePreview, parseRecipients, parseResults } from "@/lib/api/campaigns";
import { parseList as parseMarketingConsent } from "@/lib/api/marketing-consent";
import {
  parseAdmissionDetail, parseAdmissionList, parseFeeEntries, parseFeePlan, parseFeePlanList, parseFeeReceipt, parseFeeStatement, parseGuardianFees, parseLateFeesPreview, parsePending, parseProfile as parseInstitution, parseProgrammes, parseStudent, parseStudentList,
} from "@/lib/api/education";
import * as EDU from "@/lib/api/education-fixtures";
import { parseActivity, parseActivityUsage, parseEndpoints, parseEvents } from "@/lib/api/webhooks-out";
import { parseBalanceAndDebt, parseInvoice, parseOptions, parseStatement, parseTopups } from "@/lib/api/credits";
import { parsePerformance } from "@/lib/api/performance";
import { parseUsageByEmployee } from "@/lib/api/usage-by-employee";
import { parseBalance as parseMenuBalance } from "@/lib/balance/source";
import { parseBillingBalance } from "@/lib/billing-v6/balance";
import { parseResults as parseEmployeeResults } from "@/lib/api/employee-results";
import { parseActivity as parseEmployeeActivity, parseEmployee, parseEmployees, parseOwnNow } from "@/lib/api/employees";
import { parseCopyStart, parseLines } from "@/lib/api/employee-copy";
import { parseList, parseLists, parseRows } from "@/lib/api/lists";
import { parseOwnList, parseOwnListAndRent } from "@/lib/api/numbers";
import { parseCatalogue, parseReport } from "@/lib/api/reports";
import * as RPT from "@/lib/api/reports-fixtures";
import { CALL_LIST_JSON, CAMPAIGN, DETAIL_ISSUES_JSON, DETAIL_JSON as CAMPAIGN_DETAIL_JSON, DETAIL_RUNNING_JSON, LIST_JSON, PREVIEW_ISSUES_JSON, PREVIEW_JSON, RECIPIENTS_JSON, RESULTS_JSON } from "@/lib/api/campaigns-fixtures";
import { SITE as SITE_ID, SITE_JSON, SITE_LIST_JSON } from "@/lib/api/sites-fixtures";
import { parseChallan, parseTripDetail, parseTripList } from "@/lib/api/deliveries";
import { CHALLAN_JSON, TRIP as TRIP_ID, TRIP_DETAIL_JSON, TRIP_LIST_JSON, TRIP_ON_THE_WAY_JSON } from "@/lib/api/deliveries-fixtures";
import { parseEntries as parseLedgerEntries, parseReceipt as parseLedgerReceipt, parseStatement as parseLedgerStatement, parseSummary as parseLedgerSummary } from "@/lib/api/ledger";
import { COMPANY as LEDGER_COMPANY, ENTRIES_JSON, ENTRY_PAYMENT, RECEIPT_JSON, STATEMENT_JSON, SUMMARY_JSON as LEDGER_SUMMARY_JSON } from "@/lib/api/ledger-fixtures";
import { parseAvailability, parseProspect, parseSettings as parseFinderSettings, parseStats as parseProspectStats } from "@/lib/api/lead-finder";
import * as LF from "@/lib/api/lead-finder-fixtures";
import type { Handler } from "./state";

export const ROLES = ["owner", "admin", "sales", "viewer"] as const;
export type Role = (typeof ROLES)[number];

export { TENANT, LEAD, ENQ, COMPANY, CONTACT, REQUIREMENT };
export const ORDER = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb1";

export type Scenario = {
  id: string;
  /** Roles to render; default all four. */
  roles?: readonly Role[];
  /** The session level to use; default: aal2 for owner and admin (they have an authenticator), aal1 for the others. */
  aal?: "aal1" | "aal2";
  render: () => Promise<ReactElement>;
  handlers: (role: Role) => Record<string, Handler>;
  /** A text the screen must show before its text is taken: for a screen whose main part is a lazy chunk (a dynamic import has no placeholder, and a loaded machine can take longer to load it than the page stays unchanged: the form was missing from the text, a random red). The harness waits for it, up to 8 s, and then takes the text as it is, so a screen that never shows it still fails on the snapshot. */
  until?: string;
  /** Environment flags kept on from the call of `render` until the text has been taken (not only until `render` has returned): a page that draws in parts (Today with DESIGN_V6) reads the rest of its data after `render` returned. */
  env?: Record<string, string>;
};

export const tenantOf = (role: Role) => ({ id: TENANT, name: "Demo Silks (synthetic)", slug: "demo-silks", role });
/** The answer every workspace screen needs first, and the two small reads a screen may add (the plan; the AI usage, which the API gives to Owner and Admin only). */
export const base = (role: Role): Record<string, Handler> => ({
  getCards: () => [],
  readPlan: () => null,
  readVisitSettings: () => null, // people who visited (RC-VISIT1): switched off unless a scenario says otherwise
  readEmployeeResults: () => null, // results per employee: an API without them unless a scenario says otherwise
  fetchTenant: () => tenantOf(role),
  fetchDoor: () => null, // the real-data door: not told (no line, no box); the door's own tests draw it
  getPlan: () => parsePlan({ plan: "free_trial", workspace_limit: 1, trial_started_at: "2026-10-01T05:00:00Z" }),
  getAiUsage: () => {
    if (role !== "owner" && role !== "admin") throw new ApiRequestError(403, "forbidden", "Not allowed.");
    return parseAiUsage({ today_percent: 7, month_percent: 3, resets_at_today: "2026-10-10T18:30:00Z", resets_at_month: "2026-10-31T18:30:00Z", state: "ok" });
  },
});

export const props = <T,>(params: Record<string, string> = {}, search: Record<string, string> = {}): T =>
  ({ params: Promise.resolve({ tenantId: TENANT, ...params }), searchParams: Promise.resolve(search) }) as unknown as T;

const SCENARIO_LIST: Scenario[] = [];
export const add = (s: Scenario) => {
  SCENARIO_LIST.push(s);
};
export const SCENARIOS = SCENARIO_LIST;

// ---- /app ------------------------------------------------------------------------------------------------------------
add({
  id: "account-workspaces",
  render: async () => (await import("@/app/app/page")).default(),
  handlers: (role) => ({
    fetchMe: () => parseMe({ user_id: "11111111-1111-4111-8111-111111111111", memberships: [{ role, tenant: { id: TENANT, name: "Demo Silks (synthetic)", slug: "demo-silks" } }, { role: "viewer", tenant: { id: "22222222-2222-2222-2222-222222222223", name: "Second shop (synthetic)", slug: "second-shop" } }] }),
  }),
});
add({
  id: "account-just-signed-up",
  roles: ["owner"],
  render: async () => (await import("@/app/app/page")).default(),
  handlers: () => ({ fetchMe: () => parseMe({ user_id: "11111111-1111-4111-8111-111111111111", memberships: [] }), fetchAccountSetup: () => parseAccountSetup({ state: "needed", tenant_id: null, business_name: "Demo Silks (synthetic)" }) }),
});
add({
  id: "account-invited-no-workspace",
  roles: ["owner"],
  render: async () => (await import("@/app/app/page")).default(),
  handlers: () => ({ fetchMe: () => parseMe({ user_id: "11111111-1111-4111-8111-111111111111", memberships: [] }), fetchAccountSetup: () => parseAccountSetup({ state: "none", tenant_id: null, business_name: null }) }),
});
add({
  id: "account-preview-staging",
  roles: ["owner"],
  env: { PREVIEW_JOBS: "1" },
  render: async () => (await import("@/app/app/preview/page")).default(),
  handlers: () => ({}),
});
// the picker of the staging preview in each state (the choice is a cookie a test cannot send, so the form is drawn with the choice it is given): off, my business, a sample business
const previewPicker = (choice: PreviewChoice | null) => async (): Promise<ReactElement> => {
  const { PreviewPicker } = await import("@/components/v2/app/PreviewPicker");
  const { wordsFor } = await import("@/i18n/app-words");
  return PreviewPicker({ choice, words: wordsFor("en", ["preview."]) });
};
add({ id: "account-preview-picker-off", roles: ["owner"], env: { PREVIEW_JOBS: "1" }, render: previewPicker(null), handlers: () => ({}) });
add({ id: "account-preview-picker-mine", roles: ["owner"], env: { PREVIEW_JOBS: "1" }, render: previewPicker({ kind: "mine" }), handlers: () => ({}) });
add({ id: "account-preview-picker-realestate", roles: ["owner"], env: { PREVIEW_JOBS: "1" }, render: previewPicker({ kind: "sample", type: "realestate" }), handlers: () => ({}) });
add({
  id: "account-preview-bar-sample",
  roles: ["owner"],
  env: { PREVIEW_JOBS: "1" },
  render: async () => {
    const { PreviewBar } = await import("@/components/v2/app/PreviewBar");
    const { wordsFor } = await import("@/i18n/app-words");
    return <PreviewBar words={wordsFor("en", ["preview."])} choice={{ kind: "sample", type: "cars" }} />;
  },
  handlers: () => ({}),
});
add({
  id: "account-preview-bar-mine",
  roles: ["owner"],
  env: { PREVIEW_JOBS: "1" },
  render: async () => {
    const { PreviewBar } = await import("@/components/v2/app/PreviewBar");
    const { wordsFor } = await import("@/i18n/app-words");
    return <PreviewBar words={wordsFor("en", ["preview."])} choice={{ kind: "mine" }} />;
  },
  handlers: () => ({}),
});
add({
  id: "account-security",
  render: async () => (await import("@/app/app/security/page")).default({ searchParams: Promise.resolve({}) } as never),
  handlers: () => ({}),
});

// ---- small forms -----------------------------------------------------------------------------------------------------
add({
  id: "customers-new",
  render: async () => (await import("@/app/app/tenants/[tenantId]/customers/new/page")).default(props({})),
  handlers: base,
});
add({
  id: "products-new",
  render: async () => (await import("@/app/app/tenants/[tenantId]/products/new/page")).default(props({})),
  handlers: base,
});
add({
  id: "price-list",
  render: async () => (await import("@/app/app/tenants/[tenantId]/price-list/page")).default(props({})),
  handlers: (role) => ({ ...base(role), fetchItemTypes: () => TYPES, fetchLoadedPriceList: () => LOADED_LIST }), // the loaded list and the Price ranges section
});

// ---- orders ----------------------------------------------------------------------------------------------------------
add({
  id: "orders-list",
  render: async () => (await import("@/app/app/tenants/[tenantId]/orders/page")).default(props({})),
  handlers: (role) => ({
    ...base(role),
    fetchOrders: () =>
      parseOrderPage({
        items: [
          ORDER_JSON,
          { ...ORDER_JSON, id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2", order_no: 8, state: "cancelled", outcome: "cancelled", paid_paise: 882000, refunded_paise: 100000, net_paise: 782000 },
          { ...ORDER_JSON, id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb3", order_no: 9, state: "closed_paid", outcome: "won", paid_paise: 15000000, net_paise: 15000000, balance_paise: 0 },
        ],
        next_cursor: "a b",
      }),
  }),
});
add({
  id: "orders-detail",
  render: async () => (await import("@/app/app/tenants/[tenantId]/orders/[orderId]/page")).default(props({ orderId: ORDER })),
  handlers: (role) => ({
    ...base(role),
    fetchOrder: () => parseOrderDetail(DETAIL_JSON),
    fetchMembers: () => parseMembers(MEMBERS_JSON),
  }),
});

// ---- the workspace home and its five tabs --------------------------------------------------------------------------------
const TABS = {
  companies: [COMPANY_JSON, COMPANY2_JSON],
  contacts: [CONTACT_JSON],
  products: [PRODUCT_JSON],
  leads: [LEAD_JSON],
  opportunities: [OPPORTUNITY_JSON],
} as const;
for (const tab of Object.keys(TABS) as (keyof typeof TABS)[]) {
  add({
    id: `workspace-home-${tab}`,
    roles: tab === "companies" ? ROLES : ["owner"],
    render: async () => (await import("@/app/app/tenants/[tenantId]/page")).default(props({}, { tab })),
    handlers: (role) => ({
      ...base(role),
      fetchPage: () => parsePage(tab, { items: TABS[tab], next_cursor: tab === "companies" ? "abc" : null }),
      fetchDataPolicy: () => ({ real_data_allowed: false }),
    }),
  });
}
// Today: the home with no ?tab= (Job AE). What each role is given follows the database's rule (test/screens/today-fixtures.ts); with the reads failing it says "Not available yet" in each place.
add({
  id: "today",
  render: async () => (await import("@/app/app/tenants/[tenantId]/page")).default(props({}, {})),
  handlers: (role) => ({
    ...base(role),
    getToday: () => todayFor(role),
    getAgentsStatus: () => agentsStatus(),
    fetchQuotes: () => [parseQuoteSummary(SUMMARY_JSON)],
    fetchMembers: () => parseMembers(MEMBERS_JSON),
    // the store today (job AV): three visits, the first free time, the week's figure (Owner and Admin) and a visit Agent OWL proposed (everyone but a Viewer)
    getTodayVisits: () => ({ date: "2026-10-06", items: TODAY_VISITS.map((v, i) => ({ ...v, starts_at: ["2026-10-06T05:00:00Z", "2026-10-06T06:30:00Z", "2026-10-06T10:30:00Z"][i] })) }),
    getSlots: () => slotsJson("2026-10-06"),
    listVisits: () => ({ from: "2026-10-06", to: "2026-12-06", items: [parseVisitFixture(visitJson({ source: "assistant", status: "booked", date: "2026-10-08", starts_at: "2026-10-08T05:30:00Z", ends_at: "2026-10-08T06:00:00Z", created_at: "2026-10-06T03:30:00Z" }))] }),
    getAiUsageWeek: () => ({ week_percent: 12, resets_at_week: "2026-10-11T18:30:00Z" }),
    getOutboxSettings: () => ({ platform_switch_on: false, auto_send_enabled: true, per_customer_daily_limit: 3 }),
    // the words of the message held for approval (Owner and Admin), the call request (Owner), and the last 24 hours of the log (everyone but a Viewer; the clock of this test is 2026-10-06 10:00 in India)
    listOutboxApprovals: () => parseOutboxPage(outboxPage([PRICE_JSON])),
    listCallRequests: () => parseCallRequestPage(outboxPage([CALL_JSON])),
    listOutboxMessages: () =>
      parseOutboxPage(
        outboxPage([
          { ...SENT_JSON, id: "11111111-aaaa-4aaa-8aaa-0000000000a1", sent_at: "2026-10-06T02:00:00Z" },
          { ...SENT_JSON, id: "11111111-aaaa-4aaa-8aaa-0000000000a2", sent_at: "2026-10-05T20:00:00Z" },
          { ...SENT_JSON, id: "11111111-aaaa-4aaa-8aaa-0000000000a3", category: "info", sent_at: "2026-10-05T19:00:00Z" },
          { ...QUIET_JSON, scheduled_for: "2026-10-06T06:30:00Z" },
          { ...PRICE_JSON, created_at: "2026-10-06T04:45:00Z" },
        ]),
      ),
  }),
});
add({
  id: "today-unreadable",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/page")).default(props({}, {})),
  handlers: (role) => ({
    ...base(role),
    getToday: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
    getAgentsStatus: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
    fetchMembers: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
    getTodayVisits: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
    getSlots: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
    listVisits: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
    getAiUsageWeek: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
    getOutboxSettings: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
  }),
});
add({
  id: "workspace-home-empty",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/page")).default(props({}, { tab: "leads" })),
  handlers: (role) => ({ ...base(role), fetchPage: () => parsePage("leads", { items: [], next_cursor: null }), fetchDataPolicy: () => ({ real_data_allowed: true }) }),
});

// ---- company, lead, consent ------------------------------------------------------------------------------------------------
add({
  id: "company",
  render: async () => (await import("@/app/app/tenants/[tenantId]/companies/[companyId]/page")).default(props({ companyId: COMPANY }, { section: "all" })),
  handlers: (role) => ({
    ...base(role),
    fetchCompany: () => parsePage("companies", { items: [COMPANY_JSON], next_cursor: null }).items[0],
    fetchEvidencePage: () => EVIDENCE_PAGE,
    fetchClaims: () => [CLAIM, CLAIM_ACCEPTED],
  }),
});
add({
  id: "lead",
  render: async () => (await import("@/app/app/tenants/[tenantId]/leads/[leadId]/page")).default(props({ leadId: LEAD }, { section: "all" })),
  handlers: (role) => ({
    ...base(role),
    fetchLead: () => parsePage("leads", { items: [LEAD_JSON], next_cursor: null }).items[0],
    fetchEvidencePage: () => EVIDENCE_PAGE,
    fetchClaims: () => [CLAIM],
    fetchLeadEnquiries: () => [ENQUIRY],
    fetchLeadContactId: () => CONTACT,
  }),
});
// app v4 part 3: one page per customer (only with APP_V4)
const CUSTOMER_TIMELINE = {
  items: [
    { kind: "call", at: "2026-10-06T05:10:00Z", text: "Wants 20 Kanchi silk sarees for a wedding, visiting Saturday", target: { type: "phone_call", id: "c1" }, detail: { direction: "inbound", duration_s: 126, outcome: "positive" } },
    { kind: "quote", at: "2026-10-05T09:00:00Z", text: "Quote 12", target: { type: "quote", id: "99999999-9999-4999-8999-999999999912" }, detail: { status: "draft", total_paise: 4_800_000 } },
    { kind: "message_in", at: "2026-10-04T08:00:00Z", text: "Price for 20 pieces please", target: { type: "enquiry", id: "e1" }, detail: { channel: "whatsapp" } },
    { kind: "arrival", at: "2026-10-04T07:58:00Z", text: "IndiaMART", target: { type: "lead", id: LEAD }, detail: { source: "indiamart", how: "first" } },
  ],
  next_before: null,
};
add({
  id: "customer",
  render: () => withEnv({ APP_V4: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/customers/[leadId]/page")).default(props({ leadId: LEAD }))),
  handlers: (role) => ({
    ...base(role),
    fetchCustomerHead: async () => (await import("@/lib/api/customer-timeline")).parseCustomerHead({ ...LEAD_JSON, display_name: "Priya S. (synthetic)", profile: { need: "Kanchi silk sarees", quantity: "20 pieces", city: "Guntur", language: "te", source: "indiamart" } }),
    fetchTimeline: async () => (await import("@/lib/api/customer-timeline")).parseTimeline(CUSTOMER_TIMELINE),
    fetchCompany: () => parsePage("companies", { items: [COMPANY_JSON], next_cursor: null }).items[0],
    fetchLeadFollowup: () => parseLeadFollowup(FOLLOWUP_JSON),
  }),
});
// app v4 part 4: the phone calls (only with APP_V4; a Viewer has none)
const CALL_ID = "99999999-9999-4999-8999-999999999931";
const CALL_ROW = { id: CALL_ID, direction: "inbound", state: "completed", live: false, who: "Priya S. (synthetic)", purpose: "inbound", language: "te", created_at: "2026-10-06T05:10:00Z", answered_at: "2026-10-06T05:10:04Z", ended_at: "2026-10-06T05:12:10Z", elapsed_s: 126, outcome: "positive", category: "visit_booked", summary_short: "Wants 20 Kanchi silk sarees for a wedding, visiting Saturday", refuse_reason: null, lead_id: LEAD, sandbox: true, simulated: false };
const callsModule = () => import("@/lib/api/calls");
add({
  id: "phone-calls",
  roles: ["owner", "sales"],
  render: () => withEnv({ APP_V4: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}))),
  handlers: (role) => ({
    ...base(role),
    listCalls: async () => (await callsModule()).parseCallsPage({ items: [{ ...CALL_ROW, id: "99999999-9999-4999-8999-999999999932", live: true, state: "in_progress", elapsed_s: 42, outcome: null, category: null, summary_short: null }, CALL_ROW, { ...CALL_ROW, id: "99999999-9999-4999-8999-999999999933", state: "refused", refuse_reason: "outside_hours", outcome: null, category: null, summary_short: null, elapsed_s: 0 }], next_cursor: null, poll_after_s: 5 }),
  }),
});
add({
  id: "phone-call",
  roles: ["owner", "sales"],
  render: () => withEnv({ APP_V4: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/calls/[callId]/page")).default(props({ callId: CALL_ID }))),
  handlers: (role) => ({
    ...base(role),
    getCall: async () => (await callsModule()).parseCallDetail({ ...CALL_ROW, summary: "Priya wants 20 Kanchi silk sarees for a wedding on 2 November and will visit on Saturday.", captured: { saree: "Kanchi silk", quantity: "20", visit_day: "Saturday" }, transcript: role === "sales" ? null : [{ who: "assistant", text: "Namaste! I am the AI assistant of Demo Silks.", t: 1 }, { who: "caller", text: "అవును, పెళ్లి కోసం కంచి పట్టు చీరలు కావాలి.", t: 5 }], correction: null }, CALL_ID),
    fetchTimeline: async () => (await import("@/lib/api/customer-timeline")).parseTimeline(CUSTOMER_TIMELINE),
  }),
});
// job test-call: the owner's "Place a test call" (only with APP_V4 and TEST_CALL_SCREENS; the Owner's alone): the form, then the status of a placed call
add({
  id: "phone-call-test",
  roles: ["owner"],
  until: "Check and continue",
  render: () => withEnv({ APP_V4: "1", TEST_CALL_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}, { test: "1" }))),
  handlers: (role) => ({ ...base(role), listTestNumbers: async () => ({ defaultIntroduceAs: null, items: [{ id: "a1b2c3d4e5f60718", masked: "+91 ••••• 90129", label: null }, { id: "fedcba9876543210", masked: "+91 ••••• 22338", label: "Owner's phone" }] }) }),
});
add({
  id: "phone-call-test-status",
  roles: ["owner"],
  render: () => withEnv({ APP_V4: "1", TEST_CALL_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}, { test: "1", call: CALL_ID }))),
  handlers: (role) => ({
    ...base(role),
    getCall: async () => (await callsModule()).parseCallDetail({ ...CALL_ROW, direction: "outbound", state: "ringing", live: true, answered_at: null, ended_at: null, elapsed_s: 3, outcome: null, category: null, summary_short: null, summary: null, transcript: null, correction: null }, CALL_ID),
  }),
});
add({
  id: "consent",
  render: async () => (await import("@/app/app/tenants/[tenantId]/contacts/[contactId]/consent/page")).default(props({ contactId: CONTACT })),
  handlers: (role) => ({ ...base(role), fetchContact: () => parsePage("contacts", { items: [CONTACT_JSON], next_cursor: null }).items[0] }),
});

// ---- follow-ups ----------------------------------------------------------------------------------------------------------
const POLICY_VERSIONS = [parsePolicyVersion(POLICY_JSON), parsePolicyVersion({ ...POLICY_JSON, id: "99999999-9999-4999-8999-999999999998", version_no: 2, effective_from: "2026-10-08", max_touches: 4 })];
add({
  id: "followups-due",
  render: async () => (await import("@/app/app/tenants/[tenantId]/followups/page")).default(props({})),
  handlers: (role) => ({
    ...base(role),
    fetchDueList: () =>
      parseDueList({
        items: [
          ...DUE_JSON,
          { ...DUE_JSON[0], lead_id: "33333333-3333-3333-3333-333333333334", action: "wait", reason_code: "too_soon", open_draft_id: "dddddddd-dddd-4ddd-8ddd-ddddddddddd1", open_draft_channel: "whatsapp", default_channel: "whatsapp" },
        ],
        next_cursor: null,
        policy_in_force: true,
        left_out: 2,
      }),
  }),
});
add({
  id: "followups-due-empty",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/followups/page")).default(props({})),
  handlers: (role) => ({ ...base(role), fetchDueList: () => parseDueList({ items: [], next_cursor: null, policy_in_force: false, left_out: 0 }) }),
});
add({
  id: "followups-policy",
  render: async () => (await import("@/app/app/tenants/[tenantId]/followups/policy/page")).default(props({})),
  handlers: (role) => ({ ...base(role), fetchPolicyVersions: () => POLICY_VERSIONS }),
});
const approvedDraft = { ...DRAFT_JSON, id: "dddddddd-dddd-4ddd-8ddd-ddddddddddd2", status: "approved", approved_by: "ffffffff-ffff-4fff-8fff-fffffffffff1", approved_at: "2026-10-07T07:00:00+00:00", body: BODY_TEXT + " (approved)" };
add({
  id: "lead-followup",
  render: async () => (await import("@/app/app/tenants/[tenantId]/leads/[leadId]/followup/page")).default(props({ leadId: LEAD }, { section: "all" })),
  handlers: (role) => ({ ...base(role), fetchLeadFollowup: () => parseLeadFollowup({ ...FOLLOWUP_JSON, drafts: [DRAFT_JSON, approvedDraft], touches: [TOUCH_JSON] }) }),
});
add({
  id: "lead-followup-blocked",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/leads/[leadId]/followup/page")).default(props({ leadId: LEAD }, { section: "all" })),
  handlers: (role) => ({
    ...base(role),
    fetchLeadFollowup: () =>
      parseLeadFollowup({
        ...FOLLOWUP_JSON,
        gate: { ...GATE_JSON, blocked: "consent", policy_in_force: true },
        decision: null,
        channels: [{ channel: "email", blocked: "consent" }, { channel: "whatsapp", blocked: "unkeyed" }],
        drafts: [],
      }),
  }),
});
add({
  id: "requirement-questions",
  render: async () => (await import("@/app/app/tenants/[tenantId]/requirements/[requirementId]/questions/page")).default(props({ requirementId: REQUIREMENT })),
  handlers: (role) => ({
    ...base(role),
    fetchQuestionDrafts: () => [parseQuestionDraft(QUESTION_JSON), parseQuestionDraft({ ...QUESTION_JSON, id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2", question_code: "missing_quantity", question_text: "How many pieces do you need?", status: "approved" })],
  }),
});

// ---- catalogue and policy ----------------------------------------------------------------------------------------------------
const TYPES = parseItemTypes([TYPE_A_JSON, TYPE_B_JSON, TYPE_C_JSON]);
// what is loaded now (GET /price-lists/current): version 2 in force with two sample rows, version 3 waiting for a later day
const LOADED_LIST = {
  current: { version_no: 2, effective_from: "2026-11-13", item_count: 7, sample: [{ sku: "SAREE-001", name: "Maroon Kanchi pattu", sale_unit: "piece", unit_price_paise: 3850000, minimum_order_quantity: 1, tax_bps: 500 }, { sku: "SAREE-002", name: "Green Banarasi", sale_unit: "set", unit_price_paise: 1250050, minimum_order_quantity: 2, tax_bps: 1200 }] },
  upcoming: { version_no: 3, effective_from: "2026-12-01", item_count: 9 },
};
add({
  id: "item-types",
  render: async () => (await import("@/app/app/tenants/[tenantId]/item-types/page")).default(props({})) as unknown as Promise<ReactElement>, // a moved address: the harness records the redirect
  handlers: (role) => ({ ...base(role), fetchItemTypes: () => TYPES }),
});
add({
  id: "item-types-no-second-factor",
  roles: ["owner", "admin"],
  aal: "aal1",
  render: async () => (await import("@/app/app/tenants/[tenantId]/item-types/page")).default(props({})) as unknown as Promise<ReactElement>, // a moved address: the harness records the redirect
  handlers: (role) => ({ ...base(role), fetchItemTypes: () => TYPES }),
});
const POLICY_VERSION = {
  id: "55555555-5555-4555-8555-555555555555", version_no: 1, effective_from: "2026-10-01", discount_ceiling_bps: 0, shipping_flat_fee_paise: 0, shipping_free_above_paise: null, shipping_tax_bps: 0,
  validity_days: 7, new_advance_bps: 5000, repeat_advance_bps: 2500, new_net_days: 10, repeat_net_days: 45, gst_rate_bps: 500, gst_effective_from: "2026-10-01", tax_mode: "exclusive",
  rounding_mode: "half_up", repeat_credit_limit_paise: 250000, seller_state: "TG", required_inputs: ["delivery_state"], created_at: "2026-10-01T10:00:00.000000+00:00", in_force: true,
};
const QUOTE_POLICIES = parseQuotePolicyVersions([
  POLICY_VERSION,
  { ...POLICY_VERSION, id: "55555555-5555-4555-8555-555555555556", version_no: 2, effective_from: "2026-10-20", in_force: false, shipping_flat_fee_paise: 15000, shipping_free_above_paise: 5000000, discount_ceiling_bps: 500 },
]);
add({
  id: "quote-policy",
  render: async () => (await import("@/app/app/tenants/[tenantId]/quote-policy/page")).default(props({})) as unknown as Promise<ReactElement>, // a moved address: the harness records the redirect
  handlers: (role) => ({ ...base(role), fetchQuotePolicyVersions: () => QUOTE_POLICIES }),
});
add({
  id: "quote-policy-no-second-factor",
  roles: ["owner", "admin"],
  aal: "aal1",
  render: async () => (await import("@/app/app/tenants/[tenantId]/quote-policy/page")).default(props({})) as unknown as Promise<ReactElement>, // a moved address: the harness records the redirect
  handlers: (role) => ({ ...base(role), fetchQuotePolicyVersions: () => QUOTE_POLICIES }),
});
add({
  id: "followups-policy-no-second-factor",
  roles: ["owner"],
  aal: "aal1",
  render: async () => (await import("@/app/app/tenants/[tenantId]/followups/policy/page")).default(props({})),
  handlers: (role) => ({ ...base(role), fetchPolicyVersions: () => POLICY_VERSIONS }),
});
add({ id: "price-list-nothing-loaded", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/price-list/page")).default(props({})), handlers: (role) => ({ ...base(role), fetchItemTypes: () => TYPES, fetchLoadedPriceList: () => ({ current: null, upcoming: null }) }) });
add({ id: "price-list-unreadable", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/price-list/page")).default(props({})), handlers: (role) => ({ ...base(role), fetchItemTypes: () => TYPES, fetchLoadedPriceList: () => { throw new ApiRequestError(500, "boom", "x"); } }) });
add({
  id: "price-list-no-second-factor",
  roles: ["owner"],
  aal: "aal1",
  render: async () => (await import("@/app/app/tenants/[tenantId]/price-list/page")).default(props({})),
  handlers: (role) => ({ ...base(role), fetchItemTypes: () => TYPES, fetchLoadedPriceList: () => LOADED_LIST }),
});

// ---- privacy and suppression ---------------------------------------------------------------------------------------------------
const ERASURES = {
  items: [
    { id: "ee000000-0000-4000-8000-000000000001", scope: "contact", subject_id: CONTACT, status: "pending", requested_by: "11111111-1111-4111-8111-111111111111", created_at: "2026-10-05T05:00:00+00:00", execute_after: "2026-10-05T05:00:00+00:00", executed_by: null, executed_at: null, cancelled_by: null, cancelled_at: null, result: null },
    {
      id: "ee000000-0000-4000-8000-000000000002", scope: "company", subject_id: COMPANY, status: "executed", requested_by: "11111111-1111-4111-8111-111111111111", created_at: "2026-10-01T05:00:00+00:00", execute_after: "2026-10-01T05:00:00+00:00", executed_by: "11111111-1111-4111-8111-111111111111", executed_at: "2026-10-01T06:00:00+00:00", cancelled_by: null, cancelled_at: null,
      result: { request_id: "ee000000-0000-4000-8000-000000000002", scope: "company", status: "executed", dry_run: false, counts: { contacts: 2, evidence: 3 }, review: [{ table: "evidence", column: "snippet", id: "ee000000-0000-4000-8000-0000000000aa" }], review_truncated: false, exports_logged: 1, note: "Done.", replayed: false },
    },
  ],
};
add({
  id: "privacy",
  render: async () => (await import("@/app/app/tenants/[tenantId]/privacy/page")).default(props({})),
  handlers: (role) => ({
    ...base(role),
    fetchErasureRequests: () => ({ items: ERASURES.items.map(parseRequest), next_cursor: null }),
    confirmationPhrase: () => "ERASE Ravi Kumar (synthetic)",
    fetchPage: (...a: unknown[]) => (a[2] === "contacts" ? parsePage("contacts", { items: [CONTACT_JSON], next_cursor: null }) : parsePage("companies", { items: [COMPANY_JSON], next_cursor: null })),
  }),
});
add({
  id: "privacy-no-second-factor",
  roles: ["owner"],
  aal: "aal1",
  render: async () => (await import("@/app/app/tenants/[tenantId]/privacy/page")).default(props({})),
  handlers: (role) => ({
    ...base(role),
    fetchErasureRequests: () => ({ items: [], next_cursor: null }),
    fetchPage: (...a: unknown[]) => (a[2] === "contacts" ? parsePage("contacts", { items: [CONTACT_JSON], next_cursor: null }) : parsePage("companies", { items: [COMPANY_JSON], next_cursor: null })),
  }),
});
for (const [name, status] of [
  ["no-key", { key_configured: false, key_version: null, unkeyed_contacts: null }],
  ["unkeyed", { key_configured: true, key_version: 1, unkeyed_contacts: 7 }],
  ["clear", { key_configured: true, key_version: 1, unkeyed_contacts: 0 }],
] as const) {
  add({
    id: `suppression-${name}`,
    roles: name === "unkeyed" ? ROLES : ["owner"],
    render: async () => (await import("@/app/app/tenants/[tenantId]/suppression/page")).default(props({})),
    handlers: (role) => ({ ...base(role), fetchSuppressionStatus: () => parseStatus(status) }),
  });
}

// ---- assistant ------------------------------------------------------------------------------------------------------------------
add({
  id: "suggestions",
  render: async () => (await import("@/app/app/tenants/[tenantId]/suggestions/page")).default(props({})),
  handlers: (role) => ({ ...base(role), fetchAgentClaims: () => [CLAIM, CLAIM_ACCEPTED] }),
});
add({
  id: "suggestions-empty",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/suggestions/page")).default(props({})),
  handlers: (role) => ({ ...base(role), fetchAgentClaims: () => [] }),
});
const RUN = {
  id: "aa000000-0000-4000-8000-000000000001", agent_name: "selftest", agent_version: "selftest-1", status: "running", started_by: "11111111-1111-4111-8111-111111111111", company_id: COMPANY, lead_id: null,
  created_at: "2026-10-04T12:00:00+00:00", expires_at: "2026-10-04T12:15:00+00:00", finished_at: null, error_code: null, cancel_requested: false, max_writes: 6, writes_used: 3, max_tool_calls: 10, tool_calls_used: 2,
  max_input_tokens: 1000, input_tokens_used: 100, max_output_tokens: 1000, output_tokens_used: 50, max_cost_micros: 100000, cost_micros_used: 400,
};
const agentsHandlers = (role: Role, enabled: boolean): Record<string, Handler> => ({
  ...base(role),
  fetchAgentSettings: () => ({ enabled }),
  fetchRuns: () => ({ items: [parseRun(RUN), parseRun({ ...RUN, id: "aa000000-0000-4000-8000-000000000002", agent_name: "research", status: "failed", company_id: null, lead_id: LEAD, error_code: "model_failed", finished_at: "2026-10-04T12:05:00+00:00" })], next_cursor: null }),
  fetchAgentCost: () => parseAgentCost({ day: "2026-10-04", cap_micros: 2000000, settled_micros: 400, open_micros: 900, open: [{ run_id: RUN.id, step_key: "s1", reserved_micros: 900, run_status: "running", created_at: "2026-10-04T12:00:00+00:00" }] }),
  fetchPage: (...a: unknown[]) => (a[2] === "leads" ? parsePage("leads", { items: [LEAD_JSON], next_cursor: null }) : parsePage("companies", { items: [COMPANY_JSON], next_cursor: null })),
});
add({ id: "agents-on", render: async () => (await import("@/app/app/tenants/[tenantId]/agents/page")).default(props({})), handlers: (role) => agentsHandlers(role, true) });
add({ id: "agents-off", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/agents/page")).default(props({})), handlers: (role) => agentsHandlers(role, false) });

// ---- the review queue ----------------------------------------------------------------------------------------------------------------
const ICP = parseIcpConfig({ id: "44444444-4444-4444-4444-444444444444", tenant_id: TENANT, version_no: 1, engine: "icp-rules", schema_version: 1, config: {}, config_sha256: "0123456789abcdef0123456789abcdef", created_by: null, created_via: "manual", created_at: "2026-10-04T00:00:00Z" });
const REVIEW_LEADS = [
  { lead_id: LEAD, status: "new", source: "directory", created_at: "2026-10-04T01:00:00Z", company: { name: "Kanchipuram Silks Emporium", city: "Bengaluru", country: "IN", industry: "Silk Wholesale" }, contact: { full_name: "Gowtham", email: "gowtham@example.test", phone: "+0098765432", job_title: "Proprietor" }, latest_label: null, score: null, score_max_reachable: null, score_band: null, snapshot: null },
  {
    lead_id: "33333333-3333-3333-3333-333333333335", status: "new", source: "referral", created_at: "2026-10-04T02:00:00Z", company: { name: "Dharmavaram Saree Traders", city: "Dharmavaram", country: "IN", industry: "Saree Retailing" }, contact: null,
    latest_label: { id: "label-2", tenant_id: TENANT, lead_id: "33333333-3333-3333-3333-333333333335", label: "bad", reason_code: "wrong_product", icp_version_id: ICP.id, score: 35, score_max_reachable: 100, snapshot: null, created_by: "u", created_via: "manual", created_at: "2026-10-04T02:30:00Z" },
    score: 35, score_max_reachable: 100, score_band: "low_priority",
    snapshot: { factors: [{ id: "silk_saree_fit", points: 0, max_points: 25, unknown: false }, { id: "buyer_type_fit", points: 0, max_points: 20, unknown: true }, { id: "geography_fit", points: 12, max_points: 20, unknown: false }], flags: ["no_evidence"] },
  },
];
for (const [name, query] of [["blind", {}], ["unblinded", { blind: "false" }], ["unreviewed", { unreviewed: "true" }]] as const) {
  add({
    id: `review-${name}`,
    roles: name === "blind" ? ROLES : ["owner"],
    render: async () => (await import("@/app/app/tenants/[tenantId]/review/page")).default(props({}, query)),
    handlers: (role) => ({
      ...base(role),
      fetchActiveIcpConfig: () => ICP,
      fetchReviewQueue: (...a: unknown[]) => {
        const blind = (a[2] as { blind?: boolean }).blind !== false;
        return parseReviewQueuePage({
          items: REVIEW_LEADS.map((l) => (blind ? { ...l, score: null, score_band: null, snapshot: null, score_max_reachable: null } : l)),
          next_cursor: "cur1",
        });
      },
    }),
  });
}
add({
  id: "review-empty",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/review/page")).default(props({})),
  handlers: (role) => ({ ...base(role), fetchActiveIcpConfig: () => { throw new Error("none"); }, fetchReviewQueue: () => parseReviewQueuePage({ items: [], next_cursor: null }) }),
});

// ---- the enquiry: requirement and quote flow, in each state a person can meet --------------------------------------------------------
const APPROVED = { approved_by: "11111111-1111-4111-8111-111111111111", approved_at: "2026-10-06T06:00:00+00:00", status: "approved", outcome: "approved" };
const enquiryScenario = (id: string, over: { roles?: readonly Role[]; aal?: "aal1" | "aal2"; query?: Record<string, string>; handlers: (role: Role) => Record<string, Handler> }) =>
  add({
    id,
    roles: over.roles,
    aal: over.aal,
    render: async () => (await import("@/app/app/tenants/[tenantId]/enquiries/[enquiryId]/page")).default(props({ enquiryId: ENQ }, { section: "all", ...over.query })),
    handlers: (role) => ({ ...base(role), fetchEnquiry: () => ENQUIRY, ...over.handlers(role) }),
  });
const quoteSide = (role: Role, quote: object, summary: object, extra: Record<string, Handler> = {}): Record<string, Handler> => ({
  fetchRequirement: () => REQUIREMENT_CONFIRMED,
  fetchQuoteSetup: () => parseSetup(SETUP_JSON),
  fetchEnquiryQuotes: () => [parseQuoteSummary(summary)],
  fetchQuote: () => parseQuote(quote),
  fetchItemTypes: () => TYPES,
  fetchQuotePolicyVersions: () => QUOTE_POLICIES,
  ...extra,
});
enquiryScenario("enquiry-requirement-draft", { handlers: () => ({ fetchRequirement: () => REQUIREMENT_DRAFT, fetchQuoteSetup: () => parseSetup({ ...SETUP_JSON, requirement_status: "draft", missing: ["saree_type"], lines: [] }), fetchEnquiryQuotes: () => [], fetchItemTypes: () => TYPES, fetchQuotePolicyVersions: () => QUOTE_POLICIES }) });
enquiryScenario("enquiry-no-requirement", { roles: ["owner", "viewer"], handlers: () => ({ fetchRequirement: () => parseRequirementView({ ...requirementJson("draft"), requirement: null, fields: [], lines: [], flags: [], questions: [] }), fetchQuoteSetup: () => parseSetup({ ...SETUP_JSON, requirement_status: null, lines: [], missing: [] }), fetchEnquiryQuotes: () => [] }) });
enquiryScenario("enquiry-draft-quote", { handlers: (role) => quoteSide(role, QUOTE_JSON, SUMMARY_JSON) });
enquiryScenario("enquiry-draft-quote-no-second-factor", { roles: ["owner"], aal: "aal1", handlers: (role) => quoteSide(role, { ...QUOTE_JSON, needs_owner_approval: true, review_flags: ["advance_below_policy"] }, { ...SUMMARY_JSON, needs_owner_approval: true }) });
enquiryScenario("enquiry-approved-quote", {
  handlers: (role) =>
    quoteSide(role, { ...QUOTE_JSON, ...APPROVED }, { ...SUMMARY_JSON, ...APPROVED }, {
      fetchQuoteText: () => parseQuoteText(TEXT_JSON),
      fetchOrders: () => parseOrders({ items: [], next_cursor: null }),
      fetchLeadFollowup: () => parseLeadFollowup({ ...FOLLOWUP_JSON, channel: "whatsapp", channels: [{ channel: "whatsapp", blocked: null }], default_channel: "whatsapp" }),
    }),
});
enquiryScenario("enquiry-approved-quote-whatsapp-blocked", {
  roles: ["owner"],
  handlers: (role) =>
    quoteSide(role, { ...QUOTE_JSON, ...APPROVED }, { ...SUMMARY_JSON, ...APPROVED }, {
      fetchQuoteText: () => parseQuoteText(TEXT_JSON),
      fetchOrders: () => parseOrders({ items: [ORDER_JSON], next_cursor: null }),
      fetchLeadFollowup: () => parseLeadFollowup({ ...FOLLOWUP_JSON, channel: "whatsapp", channels: [{ channel: "whatsapp", blocked: "consent" }], gate: { ...GATE_JSON, blocked: "consent" }, decision: null, default_channel: "whatsapp" }),
      fetchLeadContactId: () => CONTACT,
    }),
});
enquiryScenario("enquiry-manual-quote", { roles: ["owner", "admin", "sales"], handlers: (role) => quoteSide(role, MANUAL_QUOTE_JSON, MANUAL_SUMMARY_JSON) });
enquiryScenario("enquiry-manual-quote-approved", {
  roles: ["owner"],
  handlers: (role) =>
    quoteSide(role, { ...MANUAL_QUOTE_JSON, ...APPROVED }, { ...MANUAL_SUMMARY_JSON, ...APPROVED }, {
      fetchQuoteText: () => parseQuoteText(TEXT_JSON),
      fetchOrders: () => parseOrders({ items: [], next_cursor: null }),
      fetchLeadFollowup: () => parseLeadFollowup({ ...FOLLOWUP_JSON, channel: "whatsapp", channels: [{ channel: "whatsapp", blocked: null }], default_channel: "whatsapp" }),
    }),
});
enquiryScenario("enquiry-quote-api-down", { roles: ["owner"], handlers: () => ({ fetchRequirement: () => REQUIREMENT_CONFIRMED, fetchQuoteSetup: () => { throw new ApiRequestError(503, "api_unreachable", "x"); }, fetchEnquiryQuotes: () => [] }) });
enquiryScenario("enquiry-captured-notice", { roles: ["owner"], query: { captured: "changed" }, handlers: () => ({ fetchRequirement: () => REQUIREMENT_DRAFT, fetchQuoteSetup: () => parseSetup({ ...SETUP_JSON, requirement_status: "draft", lines: [] }), fetchEnquiryQuotes: () => [], fetchItemTypes: () => TYPES, fetchQuotePolicyVersions: () => QUOTE_POLICIES }) });

// ---- when the workspace cannot be read ---------------------------------------------------------------------------------------------
add({
  id: "orders-api-down",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/orders/page")).default(props({})),
  handlers: (role) => ({ ...base(role), fetchOrders: () => { throw new ApiRequestError(503, "api_unreachable", "x"); } }),
});
add({
  id: "workspace-not-found",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/orders/page")).default(props({})),
  handlers: () => ({ fetchTenant: () => { throw new ApiRequestError(404, "not_found", "x"); } }),
});
add({
  id: "workspace-api-down",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/followups/page")).default(props({})),
  handlers: () => ({ fetchTenant: () => { throw new ApiRequestError(503, "api_unreachable", "x"); } }),
});

// ---- screens of the new menu whose data layer has not landed yet (Job AC, batch C1): a title and "Not available yet" ---------------------------------
add({ id: "quotes-list", roles: ["owner", "admin", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/quotes/page")).default(props({})), handlers: (role) => ({ ...base(role), fetchQuotes: () => [parseQuoteSummary(SUMMARY_JSON), parseQuoteSummary(MANUAL_SUMMARY_JSON)] }) });
add({ id: "quotes-empty", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/quotes/page")).default(props({})), handlers: (role) => ({ ...base(role), fetchQuotes: () => [] }) });
add({ id: "quotes-viewer", roles: ["viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/quotes/page")).default(props({})), handlers: (role) => base(role) });
// ---- store visits (job AV) -------------------------------------------------------------------------------------------------
const dayVisits = [
  parseVisitFixture(visitJson({ id: "d894bfa2-0aaf-4700-85a9-70e4fa125fc1", status: "confirmed", date: "2026-10-06", starts_at: "2026-10-06T05:00:00Z", ends_at: "2026-10-06T05:30:00Z" })),
  parseVisitFixture(visitJson({ id: "7e456fad-378a-485d-839a-5d34ee346c42", who: "Anita R.", contact_name: "Anita R.", party_size: 1, purpose: null, status: "booked", source: "assistant", date: "2026-10-06", starts_at: "2026-10-06T06:30:00Z", ends_at: "2026-10-06T07:00:00Z" })),
  parseVisitFixture(visitJson({ id: "7604201c-580a-4c63-93b4-8bc4c3b7724e", who: "Lakshmi Textiles", contact_name: null, party_size: 2, purpose: "Silk saree wholesale", status: "completed", outcome: "will_return", date: "2026-10-06", starts_at: "2026-10-06T04:30:00Z", ends_at: "2026-10-06T05:00:00Z" })),
];
add({
  id: "visits",
  render: async () => (await import("@/app/app/tenants/[tenantId]/visits/page")).default(props({}, {})),
  handlers: (role) => ({ ...base(role), listVisits: () => ({ from: "2026-10-06", to: "2026-10-06", items: dayVisits }), getSlots: () => slotsJson("2026-10-06", { "11:00": 0 }) }),
});
add({
  id: "visits-hours",
  render: async () => (await import("@/app/app/tenants/[tenantId]/visits/page")).default(props({}, { view: "hours" })),
  handlers: (role) => ({ ...base(role), getVisitSettings: () => SETTINGS }),
});
add({
  id: "visits-unreadable",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/visits/page")).default(props({}, {})),
  handlers: (role) => ({ ...base(role), listVisits: () => { throw new ApiRequestError(503, "api_unreachable", "x"); }, getSlots: () => { throw new ApiRequestError(503, "api_unreachable", "x"); } }),
});
// ---- This week, the owner's report (job BV) ---------------------------------------------------------------------------------
const reportHandlers = (role: Role): Record<string, Handler> => ({
  ...base(role),
  listVisits: () => ({ from: "2026-10-05", to: "2026-10-11", items: dayVisits }),
  getOutboxSummary: () => parseOutboxSummary({ waiting: 1, scheduled: 1, sent: 7, blocked: 2, due_now: 0, held_for_later: 1 }),
  listOutboxMessages: () => parseOutboxPage(outboxPage([{ ...SENT_JSON, reason: "owner_approved", created_at: "2026-10-06T01:00:00Z", decided_at: "2026-10-06T01:20:00Z", sent_at: "2026-10-06T01:21:00Z" }])),
  getAiUsageWeek: () => ({ week_percent: 37, resets_at_week: "2026-10-11T18:30:00Z" }),
  getReportCatalogue: () => parseCatalogue(RPT.CATALOGUE_WEEKLY_JSON),
});
add({ id: "report", render: async () => (await import("@/app/app/tenants/[tenantId]/report/page")).default(props({})), handlers: reportHandlers });
add({
  id: "report-empty",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/report/page")).default(props({})),
  handlers: (role) => ({
    ...reportHandlers(role),
    listVisits: () => ({ from: "2026-10-05", to: "2026-10-11", items: [] }),
    getOutboxSummary: () => parseOutboxSummary({ waiting: 0, scheduled: 0, sent: 0, blocked: 0, due_now: 0, held_for_later: 0 }),
    listOutboxMessages: () => parseOutboxPage(outboxPage([])),
    getAiUsageWeek: () => ({ week_percent: 0, resets_at_week: "2026-10-11T18:30:00Z" }),
  }),
});
add({
  id: "report-unreadable",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/report/page")).default(props({})),
  handlers: (role) => ({
    ...reportHandlers(role),
    listVisits: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
    getOutboxSummary: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
    listOutboxMessages: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
    getAiUsageWeek: () => { throw new ApiRequestError(503, "api_unreachable", "x"); },
  }),
});
// ---- the friendly pages for a refused or rate-limited call (job BW) -----------------------------------------------------------
add({ id: "problem-403", roles: ["owner"], render: async () => (await import("@/app/app/problem/[kind]/page")).default(props({ kind: "403" })), handlers: (role) => base(role) });
add({ id: "problem-429", roles: ["owner"], render: async () => (await import("@/app/app/problem/[kind]/page")).default(props({ kind: "429" })), handlers: (role) => base(role) });
// ---- the outbox and Agent OWL's settings (job AX) ---------------------------------------------------------------------------
const outboxItems = (status: string) => {
  const m = (over: Record<string, unknown>) => ({ ...SENT_JSON, ...over });
  if (status === "needs_approval") return [{ ...PRICE_JSON, created_at: "2026-10-06T03:12:00Z" }];
  if (status === "queued") return [{ ...QUIET_JSON, scheduled_for: "2026-10-07T03:30:00Z", created_at: "2026-10-06T00:00:00Z" }];
  if (status === "sent") return [m({ sent_at: "2026-10-06T02:00:00Z", created_at: "2026-10-06T01:59:00Z" })];
  if (status === "blocked") return [m({ id: "11111111-aaaa-4aaa-8aaa-0000000000e1", status: "blocked", reason: "stopped", reason_text: "The customer asked us to stop. Nothing more is sent.", sent_at: null, created_at: "2026-10-05T20:00:00Z" })];
  return [];
};
const outboxHandlers = (role: Role): Record<string, Handler> => ({
  ...base(role),
  // the server does the filtering now (job BE): the tab names are the API's, and blocked also holds failed
  listOutboxMessages: (_t: unknown, _i: unknown, opts: unknown) => parseOutboxPage(outboxPage(outboxItems(({ waiting: "needs_approval", scheduled: "queued", sent: "sent", blocked: "blocked" } as Record<string, string>)[(opts as { tab: string }).tab]))),
  getOutboxSummary: () => parseOutboxSummary({ waiting: 1, scheduled: 1, sent: 1, blocked: 1, due_now: 0, held_for_later: 1 }),
  getOutboxSettings: () => ({ platform_switch_on: true, auto_send_enabled: false, per_customer_daily_limit: 3, quiet_hours_start: 21, quiet_hours_end: 9 }),
  getSchedulerStatus: () => ({ ...STATUS_JSON, last_run_at: "2026-10-06T04:28:00Z", next_run_at: "2026-10-06T04:31:00Z" }),
});
add({ id: "outbox", roles: ["owner", "admin", "sales", "viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/outbox/page")).default(props({}, {})), handlers: outboxHandlers });
add({ id: "outbox-sent", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/outbox/page")).default(props({}, { tab: "sent" })), handlers: outboxHandlers });
add({ id: "outbox-blocked", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/outbox/page")).default(props({}, { tab: "blocked" })), handlers: outboxHandlers });
add({
  id: "settings-agent",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "agent" })),
  handlers: (role) => ({ ...outboxHandlers(role), getSchedulerSettings: () => SETTINGS_JSON }),
});
// JOBS (owner 19 Nov): Settings > Automation as sentences with the choice inside, the "What it will do" lines, "More choices" and ONE Save (the same three actions as the three forms of before)
add({
  id: "settings-agent-jobs",
  roles: ["owner"],
  render: async () => {
    const before = process.env.JOBS;
    process.env.JOBS = "mock";
    try {
      return await (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "agent" }));
    } finally {
      if (before === undefined) delete process.env.JOBS;
      else process.env.JOBS = before;
    }
  },
  handlers: (role) => ({ ...outboxHandlers(role), getSchedulerSettings: () => SETTINGS_JSON }),
});
add({ id: "settings-home", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/page")).default(props({}, {})), handlers: (role) => ({ ...base(role) }) });
add({ id: "settings-group-business", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/business/page")).default(props({}, {})), handlers: (role) => ({ ...base(role) }) });
add({ id: "settings-group-assistant", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/assistant/page")).default(props({}, {})), handlers: (role) => ({ ...base(role) }) });
add({ id: "settings-group-calls", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/calls/page")).default(props({}, {})), handlers: (role) => ({ ...base(role) }) });
add({ id: "settings-calls-text-retention", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/calls/text-retention/page")).default(props({}, {})), handlers: (role) => ({ ...base(role), getTextRetention: () => ({ days: 90, options: [30, 90, 180, 365] }) }) });
add({ id: "settings-calls-hand-over", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/calls/hand-over/page")).default(props({}, {})), handlers: (role) => ({ ...base(role), getHandOver: () => ({ available: true, enabled: true, phone: "+919000000011", days: [1, 2, 3, 4, 5, 6], from: 600, to: 1140 }) }) });
add({ id: "call-search", roles: ["owner", "admin"], env: { CALL_SEARCH_SCREENS: "1" }, render: async () => (await import("@/app/app/tenants/[tenantId]/calls/search/page")).default(props({}, {})), handlers: (role) => ({ ...base(role) }) });
add({ id: "settings-group-money", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/money/page")).default(props({}, {})), handlers: (role) => ({ ...base(role) }) });
add({ id: "settings-group-account", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/account/page")).default(props({}, {})), handlers: (role) => ({ ...base(role) }) });
add({ id: "help", render: async () => (await import("@/app/app/tenants/[tenantId]/help/page")).default(props({})), handlers: (role) => ({ ...base(role) }) });
// "Get help" (docs/contracts/help-tickets.md): HELP_SCREENS on, the API's list answers for Owner and Admin (Sales and Viewers: 403)
const HELP_ITEM = { id: "44444444-4444-4444-8444-444444444444", topic: "billing", state: "answered", created_at: "2026-10-09T05:00:00Z", last_message_at: "2026-10-09T06:30:00Z" };
const helpList = (role: Role) => () => {
  if (role !== "owner" && role !== "admin") throw new ApiRequestError(403, "forbidden", "Not allowed.");
  return parseHelpList({ items: [HELP_ITEM, { ...HELP_ITEM, id: "55555555-5555-4555-8555-555555555555", topic: "calls", state: "open", last_message_at: "2026-10-09T04:00:00Z" }] });
};
add({ id: "help-ask", env: { HELP_SCREENS: "1" }, render: async () => (await import("@/app/app/tenants/[tenantId]/help/page")).default(props({})), handlers: (role) => ({ ...base(role), listHelp: helpList(role) }) });
add({ id: "help-requests", env: { HELP_SCREENS: "1" }, render: async () => (await import("@/app/app/tenants/[tenantId]/help/requests/page")).default(props({})), handlers: (role) => ({ ...base(role), listHelp: helpList(role) }) });
add({
  id: "help-request-thread",
  roles: ["owner", "admin"],
  env: { HELP_SCREENS: "1" },
  render: async () => (await import("@/app/app/tenants/[tenantId]/help/requests/[ticketId]/page")).default(props({ ticketId: HELP_ITEM.id })),
  handlers: (role) => ({ ...base(role), getHelp: () => parseHelpTicket({ ticket: { ...HELP_ITEM, messages: [{ id: "m1", from: "shop", body: "We were charged twice this month.", at: HELP_ITEM.created_at }, { id: "m2", from: "stack19", body: "Sorry about that. The second charge is refunded today.", at: HELP_ITEM.last_message_at }] } }) }),
});
add({ id: "help-guide-today", render: async () => (await import("@/app/app/tenants/[tenantId]/help/[guide]/page")).default(props({ guide: "today" })), handlers: (role) => ({ ...base(role) }) });
add({ id: "help-guide-outbox-english-only", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/help/[guide]/page")).default(props({ guide: "outbox" })), handlers: (role) => ({ ...base(role) }) });
add({ id: "office", render: async () => (await import("@/app/app/tenants/[tenantId]/ai-team/page")).default(props({})), handlers: (role) => ({ ...base(role), getAgentsStatus: () => agentsStatus() }) });
add({ id: "office-agent-chosen", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/ai-team/page")).default(props({}, { agent: "quote_writer" })), handlers: (role) => ({ ...base(role), getAgentsStatus: () => agentsStatus() }) });
add({ id: "office-unreadable", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/ai-team/page")).default(props({})), handlers: (role) => ({ ...base(role), getAgentsStatus: () => { throw new ApiRequestError(503, "api_unreachable", "x"); } }) });
add({ id: "integrations", render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/page")).default(props({})), handlers: (role) => base(role) });
// the registration (KYC) card of the Phone number page: the API's status and documents on offer (Owner and Admin read the documents; the page asks only while a filing can be sent)
// sidebar v2 (5 Nov): the business's calling number, honestly "not set up yet" until telephony exists
// VoiceLink only (29 Nov): the number the workspace has (GET /numbers) or one line that we set it up
const ownNumbers = (rows: Record<string, unknown>[]): Record<string, Handler> => ({ listOwn: () => parseOwnList({ numbers: rows }), listOwnAndRent: () => parseOwnListAndRent({ numbers: rows }) });
add({ id: "phone-number", render: async () => (await import("@/app/app/tenants/[tenantId]/phone-number/page")).default(props({})), handlers: (role) => ({ ...base(role), listOwn: () => { throw new ApiRequestError(404, "not_found", "No."); } }) });
add({ id: "phone-number-mobile-on", roles: ["owner", "admin"], render: async () => (await import("@/app/app/tenants/[tenantId]/phone-number/page")).default(props({})), handlers: (role) => ({ ...base(role), ...ownNumbers([{ number: "+919876543210", display: "+91 98765 43210", type: "mobile", state: "calls_on", label: null }]) }) });
add({ id: "phone-number-landline-off", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/phone-number/page")).default(props({})), handlers: (role) => ({ ...base(role), ...ownNumbers([{ number: "+914012345678", display: "+91 40123 45678", type: "landline", state: "calls_off", label: null }]) }) });
add({ id: "phone-number-getting-ready", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/phone-number/page")).default(props({})), handlers: (role) => ({ ...base(role), ...ownNumbers([{ number: "+919876543210", display: "+91 98765 43210", type: "mobile", state: "getting_ready", label: null }]) }) });
// KYC_PER_CLIENT: "Get a phone number" and "Verify your business" also carry "Calls at once" and the calling rules (both were missing on staging, 27 Nov)
add({ id: "phone-number-account-buy", roles: ["owner"], render: () => withEnv({ PHONE_PICKER: "mock", KYC_PER_CLIENT: "mock", CALLS_PANEL: "1", PHONE_LINES_SCREENS: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/phone-number/page")).default(props({}))), handlers: (role) => ({ ...base(role), ...ownNumbers([{ number: "+919876543210", display: "+91 98765 43210", type: "mobile", state: "getting_ready", label: null }]) }) });
add({ id: "phone-number-account-verify", roles: ["owner"], render: () => withEnv({ PHONE_PICKER: "mock", KYC_PER_CLIENT: "mock", CALLS_PANEL: "1", PHONE_LINES_SCREENS: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/phone-number/page")).default(props({}, { verify: "1" }))), handlers: (role) => ({ ...base(role), ...ownNumbers([{ number: "+919876543210", display: "+91 98765 43210", type: "mobile", state: "getting_ready", label: null }]) }) });
// owner rule, 6 Nov: every menu item opens its own page. Talk to assistant (the conversation), Train how it talks (the talk-training panel, out of Settings; its API is off here, so it says it cannot be read), and the old address of My AI team
add({ id: "talk", render: async () => (await import("@/app/app/tenants/[tenantId]/talk/page")).default(props({})), handlers: (role) => ({ ...base(role), getAgentsStatus: () => agentsStatus() }) });
add({ id: "ai-team-training", render: async () => (await import("@/app/app/tenants/[tenantId]/ai-team/training/page")).default(props({})), handlers: (role) => base(role) });
add({ id: "office-old-address", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/office/page")).default(props({}, { agent: "quote_writer" })), handlers: (role) => base(role) });
add({ id: "leads-old-address", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/leads/page")).default(props({})) as unknown as Promise<ReactElement>, handlers: (role) => base(role) }); // a typed or bookmarked /leads: the harness records the redirect to /review
for (const section of ["business", "language", "security"] as const) {
  add({ id: `settings-${section}`, roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section })), handlers: (role) => ({ ...base(role), getBusinessProfile: () => ({ gstin: "27AAPFU0939F1ZV", state: "Maharashtra" }) }) });
}
// Settings > Data and > Privacy (job CC): the invented answers of the new reads
const DATA_HANDLERS = {
  getCalendarFeed: () => ({ active: true, created_at: "2026-10-06T04:00:00Z", last_used_at: null }),
  getExportFormats: () => ["tally_zip", "vyapar_xlsx", "csv", "xlsx"],
  listImportJobs: () => [{ id: "11111111-aaaa-4aaa-8aaa-0000000000d1", kind: "customers", status: "completed", counts: {}, created_at: "2026-10-05T10:00:00Z", completed_at: "2026-10-05T10:01:00Z" }],
};
const PRIVACY_HANDLERS = {
  listMyExports: () => [{ id: "11111111-aaaa-4aaa-8aaa-0000000000e2", scope: "person", status: "ready", requested_at: "2026-10-06T03:00:00Z", ready_at: "2026-10-06T03:00:30Z", expires_at: "2026-10-07T03:00:30Z", size_bytes: 12345, error_code: null }],
  listMyDeletions: () => [],
  listWorkspaceDeletions: () => [{ id: "11111111-aaaa-4aaa-8aaa-0000000000e3", kind: "workspace", status: "scheduled", requested_at: "2026-10-06T03:00:00Z", execute_after: "2026-10-20T03:00:00Z", cancelled_at: null, executed_at: null, blocked_reason: null }],
  readConsentList: () => ({
    checked: 3,
    truncated: false,
    stopped: [{ id: "11111111-aaaa-4aaa-8aaa-0000000000c1", name: "Asha Rao", reason: "opted_out", channels: { email: "unknown", whatsapp: "withdrawn", phone: "unknown" } }],
    counts: { whatsapp: { unknown: 1, granted: 1, withdrawn: 1 }, phone: { unknown: 3, granted: 0, withdrawn: 0 }, email: { unknown: 2, granted: 1, withdrawn: 0 } },
  }),
};
// the plan picker is a 404 while the feature flag is off (job DK); with it on, the screens are covered by app/app/tenants/[tenantId]/plan-screens.test.tsx
// the live call screen is a 404 while its flag is off (job DM); with it on, it is covered by app/app/tenants/[tenantId]/office/live/live-call.test.tsx
add({ id: "live-call-flag-off", roles: ["owner", "viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/office/live/page")).default(props({})), handlers: (role) => base(role) });
// design system v6 (DESIGN_V6): the two pages the new menu adds; with the flag off they are a plain 404. My assistant, with the flag on, is below (scenarios: my assistant)
add({ id: "my-assistant-flag-off", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/my-assistant/page")).default(props({})), handlers: (role) => base(role) });
add({ id: "billing-flag-off", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/billing/page")).default(props({})), handlers: (role) => base(role) });
add({ id: "plans-flag-off", roles: ["owner", "viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/plans/page")).default(props({})), handlers: (role) => base(role) });
// the new Settings cards (DESIGN_V6) with the staging-only link to the preview (PREVIEW_JOBS=1): the link is drawn below the cards
add({
  id: "settings-v6-preview-staging",
  roles: ["owner"],
  env: { DESIGN_V6: "1", PREVIEW_JOBS: "1" },
  render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, {})),
  handlers: (role) => ({ ...base(role), getProfile: () => parseProfile({ name: "Pavers Corner (synthetic)", town: "Guntur", languages: ["en", "te"], setup_complete: true }) }),
});
add({ id: "settings-business-edit", roles: ["owner", "admin", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "business" })), handlers: (role) => ({ ...base(role), getProfile: () => parseProfile({ name: "Pavers Corner (synthetic)", town: "Guntur", languages: ["en", "te"], setup_complete: true }) }) });
add({ id: "settings-business-type", roles: ["owner", "admin"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "business" })), handlers: (role) => ({ ...base(role), listPacks: async () => (await import("@/lib/packs/pack-test-kit")).packsWire().packs.map(parsePackSummary), getWorkspaceProfile: () => parseWorkspaceProfile({ name: "Pavers Corner (synthetic)", type: "hardware_store", type_name: "Hardware store", type_label: null, city: "Guntur", phone: "+00 000 000 0001", languages: ["en", "te"], logo_url: null, name_used_in: ["menu_header", "assistant_greeting", "voice_preview", "call_opening", "whatsapp_opening"], updated_at: null }) }) });
add({ id: "settings-business-fresh", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "business" })), handlers: (role) => ({ ...base(role), getWorkspaceProfile: () => parseWorkspaceProfile({ name: "My business", type: "other", type_name: null, type_label: "Pet grooming (synthetic)", city: null, phone: null, languages: [], logo_url: null, name_used_in: ["menu_header"], updated_at: null }) }) });
add({ id: "settings-profile", roles: ROLES, render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "profile" })), handlers: (role) => ({ ...base(role), getMyProfile: () => parseMyProfile({ display_name: "Asha (synthetic)", language: "te", picture: "google", picture_url: "https://lh3.googleusercontent.com/synthetic" }) }) });
add({ id: "settings-quotes", roles: ["owner", "admin"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "quotes" })), handlers: (role) => ({ ...base(role), fetchQuotePolicyVersions: () => QUOTE_POLICIES }) });
add({ id: "settings-quotes-no-second-factor", roles: ["owner"], aal: "aal1", render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "quotes" })), handlers: (role) => ({ ...base(role), fetchQuotePolicyVersions: () => QUOTE_POLICIES }) });
add({ id: "settings-data", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "data" })), handlers: (role) => ({ ...base(role), ...DATA_HANDLERS }) });
add({ id: "settings-privacy", roles: ROLES, render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "privacy" })), handlers: (role) => ({ ...base(role), ...PRIVACY_HANDLERS }) });
add({ id: "settings-members", roles: ["owner", "viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "members" })), handlers: (role) => ({ ...base(role), fetchMembers: () => parseMembers(MEMBERS_JSON) }) });
add({ id: "settings-profile-unreadable", roles: ["owner", "viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "profile" })), handlers: (role) => ({ ...base(role), getMyProfile: () => { throw new ApiRequestError(502, "upstream_error", "x"); } }) });
add({ id: "settings-members-unreadable", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "members" })), handlers: (role) => ({ ...base(role), fetchMembers: () => { throw new ApiRequestError(503, "api_unreachable", "x"); } }) });

// ---- the saree catalogue (job BC) ----------------------------------------------------------------------------------------------
const catalogueRows = (opts: unknown): Record<string, unknown>[] => {
  const o = (opts ?? {}) as { includeInactive?: boolean; fabric?: string; inStock?: boolean };
  return SUMMARIES.filter((r) => (r.active === true || o.includeInactive === true) && (!o.fabric || r.fabric === o.fabric) && (!o.inStock || r.stock_status !== "made_to_order"));
};
const catalogueHandlers = (role: Role): Record<string, Handler> => ({
  ...base(role),
  listCatalogueItems: (_t: unknown, _i: unknown, opts: unknown) => parseItemPage(pageJson(catalogueRows(opts))),
  getCatalogueItem: (_t: unknown, _i: unknown, id: unknown) => {
    if (id === ITEM_HIDDEN) return parseItem(itemJson({ id: ITEM_HIDDEN, name: "DEMO Old Banarasi (hidden)", active: false, fabric: "banarasi", fabric_label: "Banarasi", price_paise: null, price_text: null }, [photoJson(PHOTO_B1, 1)]));
    if (id === ITEM_A) return parseItem(itemJson());
    throw new ApiRequestError(404, "not_found", "x");
  },
});
const cataloguePage = async () => (await import("@/app/app/tenants/[tenantId]/catalogue/page")).default;
add({ id: "catalogue", render: async () => (await cataloguePage())(props({}, {})), handlers: catalogueHandlers });
// app v4 part 6: what is running low, in the catalogue (only with APP_V4); the Owner and an Admin may set the count
add({
  id: "catalogue-low-stock",
  roles: ["owner", "sales"],
  render: () => withEnv({ APP_V4: "1" }, async () => (await cataloguePage())(props({}, {}))),
  handlers: (role) => ({
    ...catalogueHandlers(role),
    getLowStock: async () => (await import("@/lib/api/catalogue")).parseLowStock({ items: [{ id: ITEM_A, name: "Red Kanchi silk (synthetic)", stock_status: "in_stock", quantity: 2, asked_this_week: 3, asked_is_approximate: true }, { id: "ca000000-0000-4000-8000-0000000000e1", name: "Cotton daily wear (synthetic)", stock_status: "few_left", quantity: null, asked_this_week: 0, asked_is_approximate: true }], counts_available: true }),
  }),
});
add({ id: "catalogue-filtered", roles: ["owner"], render: async () => (await cataloguePage())(props({}, { fabric: "soft_silk", stock: "few_left", q: "blue" })), handlers: catalogueHandlers });
add({ id: "catalogue-nomatch", roles: ["owner"], render: async () => (await cataloguePage())(props({}, { q: "zzz" })), handlers: catalogueHandlers });
add({ id: "catalogue-empty", roles: ["owner", "sales"], render: async () => (await cataloguePage())(props({}, {})), handlers: (role) => ({ ...base(role), listCatalogueItems: () => parseItemPage(pageJson([])) }) });
add({ id: "catalogue-unreadable", roles: ["owner"], render: async () => (await cataloguePage())(props({}, {})), handlers: (role) => ({ ...base(role), listCatalogueItems: () => { throw new ApiRequestError(503, "catalogue_unavailable", "x"); } }) });
add({ id: "catalogue-item", render: async () => (await import("@/app/app/tenants/[tenantId]/catalogue/[itemId]/page")).default(props({ itemId: ITEM_A }, {})), handlers: catalogueHandlers });
add({ id: "catalogue-item-saved", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/catalogue/[itemId]/page")).default(props({ itemId: ITEM_A }, { saved: "1" })), handlers: catalogueHandlers });
add({ id: "catalogue-item-hidden", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/catalogue/[itemId]/page")).default(props({ itemId: ITEM_HIDDEN }, {})), handlers: catalogueHandlers });
add({ id: "catalogue-item-missing", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/catalogue/[itemId]/page")).default(props({ itemId: "9d9d9d9d-9d9d-4d9d-8d9d-9d9d9d9d9d9d" }, {})), handlers: catalogueHandlers });
add({ id: "catalogue-new", roles: ["owner", "admin", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/catalogue/new/page")).default(props({}, {})), handlers: base });
add({ id: "catalogue-edit", roles: ["owner", "admin", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/catalogue/[itemId]/edit/page")).default(props({ itemId: ITEM_A }, {})), handlers: catalogueHandlers });
void summaryJson;

// ---- the Prospects tab (job lead-finder part D; it replaced job CC's map search at /retailers) ------------------------------------------
function prospectRows(...rows: unknown[]) {
  return { items: rows.map(parseProspect), nextCursor: null };
}
const finderHandlers = (availability: unknown, rows: unknown[]) => (role: Role) => ({
  ...base(role),
  readAvailability: () => (availability === null ? null : parseAvailability(availability)),
  redecideProspects: () => 0,
  listProspects: () => prospectRows(...rows),
  getProspectStats: () => parseProspectStats({ total: 18, by_status: { needs_owner: 11, skipped: 7 } }),
});
const PROSPECTS = [LF.PROSPECT, LF.PROSPECT_READY, LF.PROSPECT_LOW, LF.PROSPECT_QUALIFIED];
add({ id: "retailers", roles: ROLES, render: async () => (await import("@/app/app/tenants/[tenantId]/retailers/page")).default(props({})), handlers: finderHandlers(LF.AVAILABLE, PROSPECTS) });
// app v4 part 5: the Lead Finder with its radar, the shops it found and how it decides (only with APP_V4); positions that differ, so the radar draws
const V4_SPREAD = PROSPECTS.map((r, i) => ({ ...r, lat: 17.38 + i * 0.03, lng: 78.4 + (i % 2) * 0.05 }));
add({
  id: "retailers-v4",
  roles: ["owner", "sales"],
  render: () => withEnv({ APP_V4: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/retailers/page")).default(props({}))),
  handlers: (role) => ({ ...finderHandlers(LF.AVAILABLE, V4_SPREAD)(role), listSearches: async () => [(await import("@/lib/api/lead-finder")).parseSearch({ ...LF.SEARCH_DONE, area: "Hyderabad" })] }),
});
// JOBS (owner 19 Nov): the Researcher cards of the Lead Finder in test mode (JOBS=mock): fit ring, why it fits, talking points, Call from your phone / Plan a visit / Mark as contacted, the free-search line and "Find shops now"
add({
  id: "retailers-jobs",
  roles: ["owner", "sales"],
  render: () => withEnv({ APP_V4: "1", JOBS: "mock" }, async () => await (await import("@/app/app/tenants/[tenantId]/retailers/page")).default(props({}))),
  handlers: (role) => ({
    ...finderHandlers({ ...LF.AVAILABLE, access: "available", searches_per_month: 1, searches_left_this_month: 1 }, [LF.PROSPECT_STRONG, LF.PROSPECT_CONTACTED, LF.PROSPECT_MAYBE])(role),
    listSearches: async () => [(await import("@/lib/api/lead-finder")).parseSearch({ ...LF.SEARCH_DONE, area: "Hyderabad", finished_at: "2026-11-12T08:00:00Z" })],
  }),
});
// app v4 part 5: Customers > Map, where the customers are (only with APP_V4)
add({
  id: "map",
  render: () => withEnv({ APP_V4: "1", LEADS_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/map/page")).default(props({}))),
  handlers: (role) => ({
    ...base(role),
    listDeskLeads: () => ({
      leads: [
        { id: LEAD, contactId: null, name: "Meena Sarees (synthetic)", source: "whatsapp_inbound", status: "new", ownerUserId: null, createdAt: "2026-10-06T04:00:00Z", hot: false, profile: { city: "Guntur", area: "Brodipet" } },
        { id: "ca000000-0000-4000-8000-0000000000b1", contactId: null, name: "Lakshmi Textiles (synthetic)", source: "indiamart", status: "new", ownerUserId: null, createdAt: "2026-10-06T04:00:00Z", hot: false, profile: { city: "guntur", area: null } },
        { id: "ca000000-0000-4000-8000-0000000000b2", contactId: null, name: "Ravi K. (synthetic)", source: "indiamart", status: "new", ownerUserId: null, createdAt: "2026-10-06T04:00:00Z", hot: false, profile: { city: "Vijayawada", area: "Benz Circle" } },
        { id: "ca000000-0000-4000-8000-0000000000b3", contactId: null, name: "Anita (synthetic)", source: "meta_lead_ads", status: "new", ownerUserId: null, createdAt: "2026-10-06T04:00:00Z", hot: false, profile: null },
      ],
      nextCursor: null,
    }),
    fetchPage: () => parsePage("companies", { items: [{ ...COMPANY_JSON, type: "customer", city: "Tenali" }, { ...COMPANY_JSON, id: "ca000000-0000-4000-8000-0000000000d1", type: "supplier", city: "Chennai" }], next_cursor: null }),
    listSites: () => ({ items: [{ id: "ca000000-0000-4000-8000-0000000000c1", name: "Lake Road site (synthetic)", address_line: "12 Lake Road", city: "Guntur", pin: "522001" }], next_cursor: null }),
  }),
});
// app v4 part 8: Everything it did (only with APP_V4; the Owner's and Admin's): the calls and messages sources are read, the assistant's actions are "Not shown yet" without ASSISTANT_WORK_SCREENS
add({
  id: "everything",
  roles: ["owner", "admin", "sales"],
  render: () => withEnv({ APP_V4: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/everything/page")).default(props({}))),
  handlers: (role) => ({
    ...base(role),
    listActivityLog: async (_t: unknown, _i: unknown, opts: unknown) => {
      const kind = (opts as { kind?: string } | undefined)?.kind;
      const { parseLogPage } = await import("@/lib/api/activity-log");
      const call = { key: `call:${CALL_ID}`, kind: "call", id: CALL_ID, at: "2026-10-06T05:10:04Z", who: "assistant", direction: "inbound", state: "completed", live: false, outcome: "positive", duration_s: 126, summary: "Wants 20 Kanchi silk sarees for a wedding", contact_name: "Priya S. (synthetic)", lead_id: null, sandbox: false, simulated: false, waiting: false, undo: { state: "none", until: null }, href: null };
      const message = { key: "message:99999999-9999-4999-8999-999999999941", kind: "message", id: "99999999-9999-4999-8999-999999999941", at: "2026-10-06T05:20:00Z", who: "assistant", channel: "whatsapp", category: "followup", status: "needs_approval", reason: "money", flags: ["money"], contact_id: null, contact_name: "Meena Sarees (synthetic)", lead_id: null, scheduled_for: null, waiting: true, undo: { state: "none", until: null }, href: null };
      return parseLogPage({ items: kind === "call" ? [call] : kind === "message" ? [message] : [], next_cursor: null });
    },
  }),
});
// app v4 part 6: Sales > Money (only with APP_V4): what customers owe, what is overdue, who owes most, Remind
const MONEY_JSON = { as_of: "2026-10-14", owed_paise: 17500000, overdue_paise: 5000000, customers_owing: 2, customers_overdue: 1, paid_this_month_paise: 7000000, month_from: "2026-10-01", top: [{ account_id: "adadadad-adad-4dad-8dad-adadadadada1", company_id: "11111111-1111-4111-8111-111111111111", contact_id: "ca000000-0000-4000-8000-0000000000f1", name: "Sri Rama Builders (synthetic)", outstanding_paise: 13000000, overdue_paise: 5000000 }, { account_id: "adadadad-adad-4dad-8dad-adadadadada2", company_id: "11111111-1111-4111-8111-111111111112", contact_id: null, name: "Lakshmi Hardware (synthetic)", outstanding_paise: 4500000, overdue_paise: 0 }], complete: true };
add({
  id: "money",
  roles: ["owner", "sales"],
  render: () => withEnv({ APP_V4: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/money/page")).default(props({}))),
  handlers: (role) => ({ ...base(role), getMoneySummary: async () => (await import("@/lib/api/money")).parseMoneySummary(MONEY_JSON) }),
});
add({ id: "money-viewer", roles: ["viewer"], render: () => withEnv({ APP_V4: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/money/page")).default(props({}))), handlers: base });
add({ id: "retailers-places", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/retailers/page")).default(props({})), handlers: finderHandlers(LF.AVAILABLE_PLACES, [{ ...LF.PROSPECT, source: "google_maps", attribution: "Google Maps", source_label: "Google Maps search 'saree shops Jayanagar', 2 Nov" }, LF.PROSPECT_LOW]) });
add({ id: "retailers-school", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/retailers/page")).default(props({})), handlers: finderHandlers(LF.SCHOOL, []) });
add({ id: "retailers-unreadable", roles: ["admin"], render: async () => (await import("@/app/app/tenants/[tenantId]/retailers/page")).default(props({})), handlers: finderHandlers(null, []) });
// Settings > Lead Finder (Owner and Admin, only where the Lead Finder is available)
add({ id: "settings-leadfinder", roles: ["owner", "admin"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "leadfinder" })), handlers: (role) => ({ ...base(role), readAvailability: () => parseAvailability(LF.AVAILABLE), getFinderSettings: () => parseFinderSettings(LF.SETTINGS) }) });

// ---- the team and joining a business (job CC) ----------------------------------------------------------------------------------
const TEAM = {
  members: [
    { user_id: "11111111-1111-4111-8111-111111111111", display_name: "Asha Rao", role: "owner", joined_at: "2026-10-01T04:00:00Z", is_you: true },
    { user_id: "22222222-aaaa-4aaa-8aaa-000000000001", display_name: "Ravi Kumar", role: "sales", joined_at: "2026-10-03T04:00:00Z", is_you: false },
    { user_id: "22222222-aaaa-4aaa-8aaa-000000000002", display_name: null, role: "viewer", joined_at: null, is_you: false },
  ],
  pending_invitations: 1,
};
const INVITATIONS = [{ id: "22222222-aaaa-4aaa-8aaa-0000000000a1", role: "sales", label: "for the new cutter", status: "pending", created_at: "2026-10-05T04:00:00Z", expires_at: "2026-10-12T04:00:00Z", accepted_at: null, revoked_at: null, created_by_name: "Asha Rao" }];
add({ id: "team", roles: ROLES, render: async () => (await import("@/app/app/tenants/[tenantId]/team/page")).default(props({})), handlers: (role) => ({ ...base(role), getTeam: () => ({ ...TEAM, members: TEAM.members.map((m) => ({ ...m, is_you: m.user_id === "11111111-1111-4111-8111-111111111111" ? role === "owner" : false })) }), listInvitations: () => INVITATIONS }) });
add({ id: "team-unreadable", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/team/page")).default(props({})), handlers: (role) => ({ ...base(role), getTeam: () => { throw new ApiRequestError(429, "rate_limited", "x", undefined, undefined, 20); }, listInvitations: () => { throw new ApiRequestError(403, "forbidden", "x"); } }) });
add({ id: "join", roles: ["sales"], render: async () => (await import("@/app/app/join/page")).default(), handlers: (role) => base(role) });

// ---- WhatsApp: Connect, the chat inbox and a chat (job CC) -------------------------------------------------------------------
const WA_ACCOUNT = { configured: true, status: "active", waba_id: "123456789", phone_number_id: "987654321", display_phone: "+91 98765 43210", coexistence: false, token_ref: "SHOP_TOKEN", token_available: true, updated_at: "2026-10-06T03:00:00Z" };
const WA_TEMPLATES = { templates: [{ id: "55555555-aaaa-4aaa-8aaa-0000000000b1", name: "shop_update", language: "te", category: "utility", purpose: "followup", body: "x {{1}} y", status: "approved", updated_at: "2026-10-06T03:00:00Z" }] };
// the API of C1 #1719: the number's use is not answered yet, and one number is ignored (the Owner's list on the page)
const waHandlers = (role: Role, account: Record<string, unknown> = { ...WA_ACCOUNT, number_use: null }) => ({ ...base(role), getWhatsappAccount: () => parseAccount(account), getConnectConfig: () => null, listTemplates: () => parseTemplates(WA_TEMPLATES), listNewVersions: () => ({ toSend: 0, messages: [] }), listIgnoredNumbers: () => [{ id: "77777777-7777-4777-8777-777777777771", last3: "718", createdAt: "2026-12-23T10:00:00Z" }] });
add({ id: "whatsapp-connected", roles: ["owner", "admin"], render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/whatsapp/page")).default(props({})), handlers: (role) => waHandlers(role) });
add({ id: "whatsapp-not-connected", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/whatsapp/page")).default(props({})), handlers: (role) => ({ ...waHandlers(role, { configured: false, status: "none" }), listTemplates: () => parseTemplates({ templates: [] }) }) });
add({ id: "whatsapp-needs-attention", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/whatsapp/page")).default(props({})), handlers: (role) => waHandlers(role, { ...WA_ACCOUNT, token_available: false, status: "pending" }) });
// Connect with Facebook (Meta's sign-up window): the states the owner will see once his Meta app id and config id are on the server (C1's GET /whatsapp/connect/config); no Meta script is loaded before the press
const WA_SIGNUP = (over: Record<string, unknown>) => ({ available: true, app_id: "1234567890", config_id: "9876543210", graph_version: "v25.0", missing: [], onboarding_types: ["cloud_api"], ...over });
const waSignup = (config: Record<string, unknown>, account: Record<string, unknown> = { configured: false, status: "none" }) => ({ roles: ["owner"] as Role[], render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/whatsapp/page")).default(props({})), handlers: (role: Role) => ({ ...waHandlers(role, account), listTemplates: () => parseTemplates({ templates: [] }), getConnectConfig: () => parseConnectConfig(config) }) });
add({ id: "whatsapp-signup-ready", ...waSignup(WA_SIGNUP({})) });
add({ id: "whatsapp-signup-coexistence", ...waSignup(WA_SIGNUP({ onboarding_types: ["cloud_api", "coexistence"] })) });
add({ id: "whatsapp-signup-not-ready", ...waSignup(WA_SIGNUP({ available: false, app_id: null, config_id: null, missing: ["app_id", "config_id"] })) });
add({ id: "whatsapp-sales", roles: ["sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/whatsapp/page")).default(props({})), handlers: (role) => waHandlers(role) });
// the message templates are the third tab of Chats (owner, 16 Nov); the old address on the WhatsApp page sends there
add({ id: "chats-templates", roles: ["owner", "admin", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/chats/templates/page")).default(props({})), handlers: (role) => waHandlers(role) });
// new words for messages the business already uses: ready to send, and later Telugu approved, Hindi waiting, Kannada refused
const NEW_VERSIONS = (states: [VersionState, "new" | "old", string | null][], toSend: number): NewVersions => ({ toSend, messages: (["visit_reminder", "visit_booked"] as const).map((replaces) => ({ replaces, languages: (["te", "hi", "kn"] as const).map((language, i) => ({ language, text: "Hello {{1}}, {{2}}: {{3}}.", state: states[i][0], inUse: states[i][1], rejectCode: states[i][2] })) })) });
const versionsScreen = (data: NewVersions) => ({ roles: ["owner", "admin"] as Role[], render: async () => (await import("@/app/app/tenants/[tenantId]/chats/templates/page")).default(props({})), handlers: (role: Role) => ({ ...waHandlers(role), listNewVersions: () => data }) });
add({ id: "chats-templates-new-versions", ...versionsScreen(NEW_VERSIONS([["new", "old", null], ["new", "old", null], ["new", "old", null]], 6)) });
add({ id: "chats-templates-new-versions-answered", ...versionsScreen(NEW_VERSIONS([["approved", "new", null], ["waiting", "old", null], ["refused", "old", "INVALID_FORMAT"]], 0)) });
add({ id: "chats-templates-unreadable", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/chats/templates/page")).default(props({})), handlers: (role) => ({ ...waHandlers(role), listTemplates: () => { throw new ApiRequestError(429, "rate_limited", "x", undefined, undefined, 20); } }) });
add({ id: "whatsapp-templates-old-address", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/whatsapp/templates/page")).default(props({})) as unknown as Promise<ReactElement>, handlers: (role) => waHandlers(role) }); // a moved address: the harness records the redirect
const LEAD_ID = "33333333-aaaa-4aaa-8aaa-000000000001";
const CONVERSATIONS = { conversations: [{ lead_id: LEAD_ID, contact_id: "x", name: "Ravi Kumar", company: "WhatsApp customer 3fa9c1", phone: "+919876543210", last_at: "2026-10-06T03:30:00Z", last_direction: "in", preview: "Do you have red sarees?", last_inbound_at: "2026-10-06T03:30:00Z", window_open: true, window_expires_at: "2026-10-07T03:30:00Z", unread: true, stopped: false }, { lead_id: "33333333-aaaa-4aaa-8aaa-000000000002", contact_id: "y", name: "Asha Rao", company: null, phone: "+919876500000", last_at: "2026-10-04T03:30:00Z", last_direction: "out", preview: "Thank you, see you soon.", last_inbound_at: null, window_open: false, window_expires_at: null, unread: false, stopped: true }], next_before: null };
add({ id: "chats", roles: ["owner", "sales", "viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/chats/page")).default(props({}, {})), handlers: (role) => ({ ...base(role), listConversations: () => parseConversationPage(CONVERSATIONS) }) });
add({ id: "chats-empty", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/chats/page")).default(props({}, {})), handlers: (role) => ({ ...base(role), listConversations: () => parseConversationPage({ conversations: [], next_before: null }) }) });
add({ id: "chats-unreadable", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/chats/page")).default(props({}, {})), handlers: (role) => ({ ...base(role), listConversations: () => { throw new ApiRequestError(429, "rate_limited", "x", undefined, undefined, 30); } }) });
const THREAD = { lead_id: LEAD_ID, contact_id: "x", name: "Ravi Kumar", phone: "+919876543210", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: "2026-10-07T03:30:00Z", next_before: null, items: [
  { direction: "out", id: "44444444-aaaa-4aaa-8aaa-000000000003", at: "2026-10-06T03:40:00Z", text: "Yes, we have red sarees. The price is 4,500 each.", status: "needs_approval", reason: "money", source: "owner", delivery: null, delivered_at: null, read_at: null, delivery_error: null, failure_code: null, photos: 0 },
  { direction: "out", id: "44444444-aaaa-4aaa-8aaa-000000000002", at: "2026-10-06T03:35:00Z", text: "Welcome!", status: "sent", reason: "auto_allowed", source: "owner", delivery: "read", delivered_at: "2026-10-06T03:35:10Z", read_at: "2026-10-06T03:36:00Z", delivery_error: null, failure_code: null, photos: 1 },
  { direction: "in", id: "44444444-aaaa-4aaa-8aaa-000000000001", at: "2026-10-06T03:30:00Z", text: "Do you have red sarees?" },
] };
const chatHandlers = (role: Role, thread: Record<string, unknown> = THREAD) => ({ ...base(role), getThread: () => parseThread(thread), getOutboxSettings: () => ({ platform_switch_on: true, auto_send_enabled: false, per_customer_daily_limit: 3, quiet_hours_start: 21, quiet_hours_end: 9 }) });
add({ id: "chat", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/chats/[leadId]/page")).default(props({ leadId: LEAD_ID })), handlers: (role) => chatHandlers(role) });
add({ id: "chat-stopped", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/chats/[leadId]/page")).default(props({ leadId: LEAD_ID })), handlers: (role) => chatHandlers(role, { ...THREAD, stopped: true, window_open: false, items: [{ ...THREAD.items[0], status: "blocked", reason: "stopped" }, THREAD.items[2]] }) });

// ---- accepting a changed Terms or Privacy Policy (job CC) ----------------------------------------------------------------------
const POLICY = { current: { terms: { version: "2026-11-01", effective_from: "2026-11-10" }, privacy: { version: "2026-10-01" } }, accepted: [], needs_acceptance: { terms: true, privacy: true }, blocking: true };
add({ id: "accept", roles: ["owner"], render: async () => (await import("@/app/app/accept/page")).default({ searchParams: Promise.resolve({}) }), handlers: (role) => ({ ...base(role), getPolicyStatus: () => parsePolicyStatus(POLICY) }) });

// ---- business types (job CL): the same screens for a construction and an education workspace ---------------------------------------------------------------
// The words, modules and fields are the real files of packages/packs through the API's shapes (lib/packs/pack-test-kit). Every scenario above runs with NO pack handler (a server with no pack routes: the product as it
// always was), and `today-default-pack` below runs the default business type of an existing workspace and must read exactly like `today`.
const CONSTRUCTION = otherPackIds().find((i) => workspacePack(i).modules.includes("deliveries"))!;
// a business type that ships no example data (the Lead Desk types): Today must not offer to load an empty sample
// the first pack by name without example data was "auto_dealer" until 29 Nov 2026 (41 more types were added); the snapshot is that one
const NO_EXAMPLES = selectableIds().find((i) => i === "auto_dealer" && !workspacePack(i).hasExampleData) ?? selectableIds().find((i) => !workspacePack(i).hasExampleData)!;
const EDUCATION = otherPackIds().find((i) => workspacePack(i).modules.includes("fees"))!;
const packOf = (id: string, source: "signup" | "default" | "legacy" = "signup") => () => workspacePack(id, source);
const packCardReads: Record<string, Handler> = {
  listTrips: () => parseTripList(TRIP_LIST_JSON),
  listMaterialQuotes: () => parseMaterialQuoteList(QUOTE_LIST_JSON),
  getLedgerSummary: () => parseLedgerSummary(LEDGER_SUMMARY_JSON),
};

const fieldsOf = (id: string) => () => packFields(id);
const SECURITY_FIRST_LEVEL = () => ({ level: "aal1" as const, neededFor: ["approvals", "whatsapp_connect", "rules_and_prices", "imports_and_exports", "team_and_privacy"] });
const SAMPLE_NONE = () => ({ loaded: false, counts: { companies: 0, contacts: 0, leads: 0, products: 0 } });
const SAMPLE_LOADED = () => ({ loaded: true, counts: { companies: 2, contacts: 3, leads: 3, products: 4 } });
const PROFILE_DONE = () => parseProfile({ name: "Pavers Corner (synthetic)", town: "Guntur", languages: ["en", "te"], setup_complete: true });
const PROFILE_NEW = () => parseProfile({ name: "My business", town: null, languages: ["en"], setup_complete: false });
const todayBase = SCENARIO_LIST.find((s) => s.id === "today")!.handlers;
const startPage = async () => (await import("@/app/app/tenants/[tenantId]/start/page")).default(props({}));
const todayPage = (query: Record<string, string> = {}) => async () => (await import("@/app/app/tenants/[tenantId]/page")).default(props({}, query));
add({ id: "start-classic", roles: ["owner"], render: startPage, handlers: (role) => ({ ...base(role), getProfile: PROFILE_NEW }) });
add({ id: "start-construction", roles: ["owner", "sales"], render: startPage, handlers: (role) => ({ ...base(role), getWorkspacePack: packOf(CONSTRUCTION), getProfile: PROFILE_NEW, getAccountSecurity: SECURITY_FIRST_LEVEL }) });
add({ id: "start-education-done-profile", roles: ["admin"], render: startPage, handlers: (role) => ({ ...base(role), getWorkspacePack: packOf(EDUCATION), getProfile: PROFILE_DONE, getAccountSecurity: SECURITY_FIRST_LEVEL }) });
add({ id: "today-default-pack", roles: ["owner"], render: todayPage(), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(defaultPackId(), "legacy"), getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE }) });
// the Lead Finder's businesses that need a person join "Needs you" (job lead-finder part D): one short row each, and one for the rest
add({ id: "today-prospects", roles: ["owner", "sales"], render: todayPage(), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(defaultPackId(), "legacy"), getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE, readAvailability: () => parseAvailability(LF.AVAILABLE), listProspects: () => prospectRows(LF.PROSPECT_LOW, { ...LF.PROSPECT, status: "needs_owner" }), getProspectStats: () => parseProspectStats({ total: 18, by_status: { needs_owner: 11, skipped: 7 } }) }) });
add({ id: "today-construction", roles: ["owner", "sales"], render: todayPage(), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(CONSTRUCTION), ...packCardReads, getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE, getAccountSecurity: SECURITY_FIRST_LEVEL }) });
add({ id: "today-education-example-loaded", roles: ["owner"], render: todayPage({ example: "loaded" }), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(EDUCATION), ...eduCardReads, getExampleStatus: SAMPLE_LOADED, getProfile: PROFILE_DONE }) });
add({ id: "today-no-example-data", roles: ["owner"], render: todayPage(), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(NO_EXAMPLES), getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE }) });
add({ id: "today-example-failed", roles: ["owner"], render: todayPage({ example: "unavailable" }), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(CONSTRUCTION), ...packCardReads, getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE }) });
add({ id: "today-example-removed-some-kept", roles: ["owner"], render: todayPage({ example: "removed", kept: "3" }), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(CONSTRUCTION), ...packCardReads, getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE }) });

// Today in the design system v6 (DESIGN_V6): the page draws in parts as they are read (the band, "Needs you", the rest). The text must be the same whether the parts arrive together or one by one, and the same as when the page waited for everything.
const TODAY_V6_ENV = { DESIGN_V6: "1", LEADS_SCREENS: "mock", OUTREACH_SCREENS: "mock", TASK_SCREENS: "mock", CALL_SCREENS: "mock" };
add({ id: "today-v6", env: TODAY_V6_ENV, render: todayPage(), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(defaultPackId(), "legacy"), getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE }) });
add({ id: "today-v6-day-one", roles: ["owner", "admin"], env: { ...TODAY_V6_ENV, ASSISTANT_STATUS: "mock" }, render: todayPage(), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(defaultPackId(), "legacy"), getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE }) });
add({ id: "today-v6-example-loaded", roles: ["owner"], env: TODAY_V6_ENV, render: todayPage({ example: "loaded" }), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(CONSTRUCTION), ...packCardReads, getExampleStatus: SAMPLE_LOADED, getProfile: PROFILE_DONE }) });
add({ id: "today-v6-education", roles: ["owner"], env: TODAY_V6_ENV, render: todayPage(), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(EDUCATION), ...eduCardReads, getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE }) });
const school = (role: Role): Record<string, Handler> => ({ ...base(role), getWorkspacePack: packOf(EDUCATION) });
const eduCardReads: Record<string, Handler> = {
  runReport: (_t: unknown, _tenant: unknown, code: unknown) => parseReport(code === "education.today" ? EDU.TODAY_REPORT_JSON : code === "education.funnel" ? EDU.FUNNEL_REPORT_JSON : EDU.COLLECTION_REPORT_JSON),
  listCampaigns: () => parseCampaignList(LIST_JSON),
  listVisits: () => ({ from: "2026-10-06", to: "2026-10-06", items: [] }),
};
const edu = (path: "programmes" | "marks" | "students" | "students/new" | "students/import" | "students/[studentId]" | "students/[studentId]/edit" | "admissions" | "admissions/new" | "admissions/[admissionId]" | "announcements" | "announcements/new" | "fees" | "fees/pending" | "fees/plans" | "fees/plans/new" | "fees/plans/[planId]" | "fees/plans/[planId]/edit" | "fees/students/[studentId]" | "fees/receipt/[entryId]", params: Record<string, string> = {}, query: Record<string, string> = {}) => async () => {
  const loaders = {
    programmes: () => import("@/app/app/tenants/[tenantId]/programmes/page"),
    marks: () => import("@/app/app/tenants/[tenantId]/marks/page"),
    students: () => import("@/app/app/tenants/[tenantId]/students/page"),
    "students/new": () => import("@/app/app/tenants/[tenantId]/students/new/page"),
    "students/import": () => import("@/app/app/tenants/[tenantId]/students/import/page"),
    "students/[studentId]": () => import("@/app/app/tenants/[tenantId]/students/[studentId]/page"),
    "students/[studentId]/edit": () => import("@/app/app/tenants/[tenantId]/students/[studentId]/edit/page"),
    admissions: () => import("@/app/app/tenants/[tenantId]/admissions/page"),
    "admissions/new": () => import("@/app/app/tenants/[tenantId]/admissions/new/page"),
    "admissions/[admissionId]": () => import("@/app/app/tenants/[tenantId]/admissions/[admissionId]/page"),
    announcements: () => import("@/app/app/tenants/[tenantId]/announcements/page"),
    "announcements/new": () => import("@/app/app/tenants/[tenantId]/announcements/new/page"),
    fees: () => import("@/app/app/tenants/[tenantId]/fees/page"),
    "fees/pending": () => import("@/app/app/tenants/[tenantId]/fees/pending/page"),
    "fees/plans": () => import("@/app/app/tenants/[tenantId]/fees/plans/page"),
    "fees/plans/new": () => import("@/app/app/tenants/[tenantId]/fees/plans/new/page"),
    "fees/plans/[planId]": () => import("@/app/app/tenants/[tenantId]/fees/plans/[planId]/page"),
    "fees/plans/[planId]/edit": () => import("@/app/app/tenants/[tenantId]/fees/plans/[planId]/edit/page"),
    "fees/students/[studentId]": () => import("@/app/app/tenants/[tenantId]/fees/students/[studentId]/page"),
    "fees/receipt/[entryId]": () => import("@/app/app/tenants/[tenantId]/fees/receipt/[entryId]/page"),
  } as const;
  return ((await loaders[path]()) as unknown as { default: (p: unknown) => Promise<React.ReactElement> }).default(props(params, query));
};
const eduReads = (over: Record<string, Handler> = {}): Record<string, Handler> => ({
  getInstitutionProfile: () => parseInstitution(EDU.PROFILE_JSON),
  listProgrammes: () => parseProgrammes(EDU.PROGRAMMES_JSON),
  listContactNames: () => [{ id: EDU.GUARDIAN, name: "Ravi Kumar (synthetic)" }, { id: "22222222-2222-4222-8222-2222222222ab", name: "Lakshmi Devi (synthetic)" }],
  ...over,
});
add({ id: "programmes-education", roles: ["owner", "sales"], render: edu("programmes"), handlers: (role) => ({ ...school(role), ...eduReads() }) });
add({ id: "programmes-education-new", roles: ["owner"], render: edu("programmes"), handlers: (role) => ({ ...school(role), ...eduReads({ getInstitutionProfile: () => parseInstitution(EDU.PROFILE_NONE_JSON), listProgrammes: () => [] }) }) });
// job DP: "Send marks to parents" (a school; the Owner and an Admin open it), drawn in test mode: the note that marks are not stored, the choices, and the empty log
add({
  id: "marks-education",
  roles: ["owner", "admin"],
  render: async () => {
    const before = process.env.MARKS_SCREENS;
    process.env.MARKS_SCREENS = "mock";
    try {
      return await edu("marks")();
    } finally {
      if (before === undefined) delete process.env.MARKS_SCREENS;
      else process.env.MARKS_SCREENS = before;
    }
  },
  handlers: (role) => ({ ...school(role), ...eduReads() }),
});
add({ id: "students-education", roles: ["owner", "sales"], render: edu("students", {}, { saved: "1" }), handlers: (role) => ({ ...school(role), ...eduReads({ listStudents: () => parseStudentList(EDU.STUDENT_LIST_JSON) }) }) });
add({ id: "students-education-empty", roles: ["owner"], render: edu("students"), handlers: (role) => ({ ...school(role), ...eduReads({ listStudents: () => parseStudentList({ items: [], next_cursor: null }) }) }) });
add({ id: "students-education-filtered", roles: ["admin"], render: edu("students", {}, { programme: EDU.PROGRAMME, status: "left" }), handlers: (role) => ({ ...school(role), ...eduReads({ listStudents: () => parseStudentList({ items: [EDU.STUDENT_LEFT_JSON], next_cursor: "c1" }) }) }) });
add({ id: "student-new-education", roles: ["owner"], render: edu("students/new"), handlers: (role) => ({ ...school(role), ...eduReads() }) });
add({ id: "student-new-sibling-education", roles: ["admin"], render: edu("students/new", {}, { contact: EDU.GUARDIAN }), handlers: (role) => ({ ...school(role), ...eduReads(), fetchContact: () => ({ id: EDU.GUARDIAN, full_name: "Ravi Kumar (synthetic)" }) }) });
add({ id: "student-edit-education", roles: ["owner"], render: edu("students/[studentId]/edit", { studentId: EDU.STUDENT }), handlers: (role) => ({ ...school(role), ...eduReads({ getStudent: () => parseStudent(EDU.STUDENT_JSON) }) }) });
add({ id: "students-import-education", roles: ["owner"], render: edu("students/import"), handlers: (role) => ({ ...school(role) }) });
const studentRead = (json: unknown) => ({ getStudent: () => parseStudent(json), getGuardianFees: () => parseGuardianFees(EDU.GUARDIAN_FEES_JSON) });
add({ id: "student-detail-education", roles: ["owner", "sales"], render: edu("students/[studentId]", { studentId: EDU.STUDENT }, { saved: "1" }), handlers: (role) => ({ ...school(role), ...studentRead(EDU.STUDENT_JSON) }) });
add({ id: "student-detail-left-education", roles: ["admin"], render: edu("students/[studentId]", { studentId: EDU.STUDENT2 }), handlers: (role) => ({ ...school(role), ...studentRead(EDU.STUDENT_LEFT_JSON) }) });
add({ id: "student-detail-erased-education", roles: ["owner"], render: edu("students/[studentId]", { studentId: EDU.STUDENT2 }), handlers: (role) => ({ ...school(role), ...studentRead(EDU.STUDENT_ERASED_JSON) }) });
add({ id: "fees-education", roles: ["owner", "sales"], render: edu("fees"), handlers: (role) => ({ ...school(role), ...eduCardReads, listFeePlans: () => parseFeePlanList(EDU.PLAN_LIST_JSON), getLateFeesPreview: () => parseLateFeesPreview(EDU.LATE_FEES_JSON) }) });
add({ id: "fees-education-noplans", roles: ["owner"], render: edu("fees"), handlers: (role) => ({ ...school(role), ...eduCardReads, listFeePlans: () => [], getLateFeesPreview: () => parseLateFeesPreview({ ...EDU.LATE_FEES_JSON, count: 0, total_paise: 0, rows: [] }) }) });
add({ id: "fees-pending-education", roles: ["owner", "sales"], render: edu("fees/pending"), handlers: (role) => ({ ...school(role), ...eduReads(), listPending: () => parsePending(EDU.PENDING_JSON) }) });
add({ id: "fees-pending-education-empty", roles: ["owner"], render: edu("fees/pending", {}, { programme: EDU.PROGRAMME }), handlers: (role) => ({ ...school(role), ...eduReads(), listPending: () => parsePending({ items: [], next_cursor: null }) }) });
add({ id: "fee-plans-education", roles: ["owner", "sales"], render: edu("fees/plans"), handlers: (role) => ({ ...school(role), ...eduReads(), listFeePlans: () => parseFeePlanList(EDU.PLAN_LIST_JSON) }) });
add({ id: "fee-plans-education-empty", roles: ["owner"], render: edu("fees/plans"), handlers: (role) => ({ ...school(role), ...eduReads(), listFeePlans: () => [] }) });
add({ id: "fee-plan-new-education", roles: ["owner"], render: edu("fees/plans/new"), handlers: (role) => ({ ...school(role), ...eduReads() }) });
add({ id: "fee-plan-copy-education", roles: ["admin"], render: edu("fees/plans/new", {}, { from: EDU.PLAN }), handlers: (role) => ({ ...school(role), ...eduReads(), getFeePlan: () => parseFeePlan(EDU.PLAN_DETAIL_JSON) }) });
add({ id: "fee-plan-detail-education", roles: ["owner", "sales"], render: edu("fees/plans/[planId]", { planId: EDU.PLAN }, { saved: "1" }), handlers: (role) => ({ ...school(role), ...eduReads(), getFeePlan: () => parseFeePlan(EDU.PLAN_DETAIL_JSON) }) });
add({ id: "fee-plan-detail-free-education", roles: ["owner"], render: edu("fees/plans/[planId]", { planId: EDU.PLAN }), handlers: (role) => ({ ...school(role), ...eduReads(), getFeePlan: () => parseFeePlan({ ...EDU.PLAN_DETAIL_JSON, assigned: 0, late_fee_kind: "per_day", late_fee_paise: 5000, late_fee_cap_paise: 100000 }) }) });
add({ id: "fee-plan-edit-education", roles: ["owner"], render: edu("fees/plans/[planId]/edit", { planId: EDU.PLAN }), handlers: (role) => ({ ...school(role), ...eduReads(), getFeePlan: () => parseFeePlan({ ...EDU.PLAN_DETAIL_JSON, assigned: 0 }) }) });
const feeReads = (statement: unknown = EDU.FEE_STATEMENT_JSON): Record<string, Handler> => ({ getStudentFees: () => parseFeeStatement(statement), getStudentFeeEntries: () => parseFeeEntries(EDU.FEE_ENTRIES_JSON), listFeePlans: () => parseFeePlanList(EDU.PLAN_LIST_JSON) });
add({ id: "fees-student-education", roles: ["owner", "sales"], render: edu("fees/students/[studentId]", { studentId: EDU.STUDENT }), handlers: (role) => ({ ...school(role), ...feeReads() }) });
add({ id: "fees-student-noplan-education", roles: ["owner", "sales"], render: edu("fees/students/[studentId]", { studentId: EDU.STUDENT }), handlers: (role) => ({ ...school(role), ...feeReads({ ...EDU.FEE_STATEMENT_JSON, assignment: null }) }) });
add({ id: "fees-receipt-education", roles: ["owner", "sales"], render: edu("fees/receipt/[entryId]", { entryId: EDU.FEE_PAYMENT }), handlers: (role) => ({ ...school(role), getFeeReceipt: () => parseFeeReceipt(EDU.FEE_RECEIPT_JSON) }) });
add({ id: "admissions-education", roles: ["owner", "sales"], render: edu("admissions", {}, { saved: "1" }), handlers: (role) => ({ ...school(role), ...eduReads({ listAdmissions: () => parseAdmissionList(EDU.ADMISSIONS_JSON) }) }) });
add({ id: "admissions-education-empty", roles: ["owner"], render: edu("admissions"), handlers: (role) => ({ ...school(role), ...eduReads({ listAdmissions: () => parseAdmissionList({ items: [], next_cursor: null }) }) }) });
add({ id: "admission-new-education", roles: ["owner", "sales"], render: edu("admissions/new"), handlers: (role) => ({ ...school(role), ...eduReads() }) });
const admissionRead = (json: unknown): Record<string, Handler> => ({ getAdmission: () => parseAdmissionDetail(json), ...eduReads(), listFeePlans: () => parseFeePlanList(EDU.PLAN_LIST_JSON) });
add({ id: "admission-detail-campus-education", roles: ["owner", "sales"], render: edu("admissions/[admissionId]", { admissionId: EDU.ADMISSION }, { saved: "1" }), handlers: (role) => ({ ...school(role), ...admissionRead(EDU.ADMISSION_DETAIL_JSON) }) });
add({ id: "admission-detail-application-education", roles: ["owner", "sales"], render: edu("admissions/[admissionId]", { admissionId: EDU.ADMISSION }), handlers: (role) => ({ ...school(role), ...admissionRead({ ...EDU.ADMISSION_DETAIL_JSON, stage: "application", events: [...EDU.ADMISSION_DETAIL_JSON.events, { stage: "application", lost_reason: null, at: "2026-10-12T05:00:00+00:00" }] }) }) });
add({ id: "admission-detail-lost-education", roles: ["owner"], render: edu("admissions/[admissionId]", { admissionId: EDU.ADMISSION }), handlers: (role) => ({ ...school(role), ...admissionRead({ ...EDU.ADMISSION_DETAIL_JSON, stage: "lost", lost_reason: "fees", events: [...EDU.ADMISSION_DETAIL_JSON.events, { stage: "lost", lost_reason: "fees", at: "2026-10-13T05:00:00+00:00" }] }) }) });
add({ id: "admission-detail-admitted-education", roles: ["admin"], render: edu("admissions/[admissionId]", { admissionId: EDU.ADMISSION }), handlers: (role) => ({ ...school(role), ...admissionRead({ ...EDU.ADMISSION_DETAIL_JSON, stage: "admitted", student_id: EDU.STUDENT }) }) });
const CAMPAIGN_EVENT = { kind: "event", name: "Parents meeting (synthetic)", message_text: "Hello {{name}}, the parents meeting is on {{due_date}}. {{business}}", call_after_step: null, steps: [{ offset_days: -2, time: "10:00" }] };
const CAMPAIGN_JSON_EVENT = { ...CAMPAIGN_DETAIL_JSON, ...CAMPAIGN_EVENT, issues: undefined, issue_text: undefined, sending_on: undefined, total_amount_paise: 0 };
const campaignsPage = async () => (await import("@/app/app/tenants/[tenantId]/campaigns/page")).default(props({}, { saved: "1" }));
const campaignOf = (tab: string | null, extra: Record<string, string> = {}) => async () => (await import("@/app/app/tenants/[tenantId]/campaigns/[campaignId]/page")).default(props({ campaignId: CAMPAIGN }, { ...(tab ? { tab } : {}), ...extra }));
const campaignReads = (detail: unknown = CAMPAIGN_DETAIL_JSON): Record<string, Handler> => ({ getCampaign: () => parseDetail(detail), listRecipients: () => parseRecipients(RECIPIENTS_JSON), getPreview: () => parsePreview(PREVIEW_JSON), getResults: () => parseResults(RESULTS_JSON) });
add({ id: "campaigns-construction", roles: ["owner", "admin", "sales"], render: campaignsPage, handlers: (role) => ({ ...cons(role), listCampaigns: () => parseCampaignList(LIST_JSON) }) });
add({ id: "campaigns-construction-empty", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/campaigns/page")).default(props({})), handlers: (role) => ({ ...cons(role), listCampaigns: () => parseCampaignList({ items: [], next_cursor: null }) }) });
add({ id: "campaign-new-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/campaigns/new/page")).default(props({})), handlers: (role) => ({ ...cons(role), listTemplates: () => parseTemplates({ templates: [{ id: "7e000000-0000-4000-8000-000000000001", name: "payment_reminder_en", language: "en", purpose: "reminder", status: "approved" }] }) }) });
add({ id: "campaign-new-education", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/campaigns/new/page")).default(props({})), handlers: (role) => ({ ...base(role), getWorkspacePack: packOf(EDUCATION), listTemplates: () => parseTemplates({ templates: [] }) }) });
add({ id: "campaign-edit-construction", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/campaigns/[campaignId]/edit/page")).default(props({ campaignId: CAMPAIGN })), handlers: (role) => ({ ...cons(role), ...campaignReads(), listTemplates: () => parseTemplates({ templates: [] }) }) });
// the old address of one campaign's own call settings opens the campaign: no call reads them (25 Dec 2026)
add({
  id: "campaign-call-settings-construction",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/campaigns/[campaignId]/call-settings/page")).default(props({ campaignId: CAMPAIGN })) as unknown as React.ReactElement,
  handlers: (role) => cons(role),
});
add({ id: "campaign-overview-issues", roles: ["owner", "sales"], render: campaignOf(null), handlers: (role) => ({ ...cons(role), ...campaignReads(DETAIL_ISSUES_JSON) }) });
add({ id: "campaign-audience", roles: ["owner", "sales"], render: campaignOf("audience"), handlers: (role) => ({ ...cons(role), ...campaignReads() }) });
add({ id: "campaign-approve", roles: ["owner", "sales"], render: campaignOf("approve"), handlers: (role) => ({ ...cons(role), ...campaignReads() }) });
add({ id: "campaign-approve-issues", roles: ["owner"], render: campaignOf("approve"), handlers: (role) => ({ ...cons(role), ...campaignReads(DETAIL_ISSUES_JSON), getPreview: () => parsePreview(PREVIEW_ISSUES_JSON) }) });
const OFFER_DETAIL = { ...CAMPAIGN_DETAIL_JSON, kind: "offer", offer_label: "Silk sarees", weekly_cap: 2, message_text: "Hello {{name}}, {{business}} has a new collection: {{label}}. Reply STOP to unsubscribe." };
const OFFER_PREVIEW = { ...PREVIEW_JSON, offer: { recipients: 40, will_receive: 31, left_out: { stopped: 2, marketing_withdrawn: 3, no_marketing_consent: 4, no_whatsapp: 0 }, cost: { messages_at_most: 31, paise_each: 60, paise_at_most: 1860, rate_source: "estimate", before_gst: true } } };
const OFFER_TEMPLATES = { templates: [{ id: "72d117e4-2c05-5be8-9c28-824bd4e4dcc6", name: "new_collection_offer", language: "en", purpose: "offer", status: "approved", body: "Hello {{1}}, {{2}} has a new collection: {{3}}. Reply STOP to unsubscribe." }] };
const offerOn = <T,>(run: () => Promise<T>) => withEnv({ OFFER_SCREENS: "1" }, run);
add({ id: "offer-new", roles: ["owner", "sales"], render: () => offerOn(async () => (await import("@/app/app/tenants/[tenantId]/campaigns/new-offer/page")).default(props({}))), handlers: (role) => ({ ...cons(role), listTemplates: () => parseTemplates(OFFER_TEMPLATES) }) });
add({ id: "offer-new-no-template", roles: ["owner"], render: () => offerOn(async () => (await import("@/app/app/tenants/[tenantId]/campaigns/new-offer/page")).default(props({}))), handlers: (role) => ({ ...cons(role), listTemplates: () => parseTemplates({ templates: [] }) }) });
add({ id: "offer-audience", roles: ["owner", "sales"], render: () => offerOn(campaignOf("audience")), handlers: (role) => ({ ...cons(role), ...campaignReads(OFFER_DETAIL) }) });
add({ id: "offer-approve", roles: ["owner", "sales"], render: () => offerOn(campaignOf("approve")), handlers: (role) => ({ ...cons(role), ...campaignReads(OFFER_DETAIL), getPreview: () => parsePreview(OFFER_PREVIEW) }) });
add({ id: "campaign-results", roles: ["owner", "admin"], render: campaignOf("results"), handlers: (role) => ({ ...cons(role), ...campaignReads(DETAIL_RUNNING_JSON) }) });
// JOBS (owner 19 Nov): the Jobs page in test mode (JOBS=mock: the made-up jobs of the demo shop); the Owner and an Admin switch, the others read
add({
  id: "jobs-mock",
  roles: ["owner", "admin", "sales"],
  render: async () => {
    const before = process.env.JOBS;
    process.env.JOBS = "mock";
    try {
      return await (await import("@/app/app/tenants/[tenantId]/jobs/page")).default(props({}));
    } finally {
      if (before === undefined) delete process.env.JOBS;
      else process.env.JOBS = before;
    }
  },
  handlers: (role) => ({ ...cons(role) }),
});
// JOBS: Start a job (owner 19 Nov): the box, the examples and the suggested jobs of the pack (the saree shop's four, the plain three for another business type); Sales read one sentence
const jobsNew = (search: Record<string, string> = {}) => async () => {
  const before = process.env.JOBS;
  process.env.JOBS = "mock";
  try {
    return await (await import("@/app/app/tenants/[tenantId]/jobs/new/page")).default(props({}, search));
  } finally {
    if (before === undefined) delete process.env.JOBS;
    else process.env.JOBS = before;
  }
};
// JOBS: ONE job's page in test mode (JOBS=mock): Call every new enquiry (running, the full page) and the follow-up job that failed (the reason and its fix); Owner and Admin change, Sales reads
const jobPageOf = (jobId: string) => async () => {
  const before = process.env.JOBS;
  process.env.JOBS = "mock";
  try {
    return await (await import("@/app/app/tenants/[tenantId]/jobs/[jobId]/page")).default(props({ jobId }));
  } finally {
    if (before === undefined) delete process.env.JOBS;
    else process.env.JOBS = before;
  }
};
// JOBS (owner 19 Nov, mocks r3-01, r3-02, r3-07): the Jobs page as the renamed Office in each state: the grouped list, a filter, "Off", the New job sheet open (the live preview cards), the empty page with its three cards, and the loading skeleton. Owner and Admin start jobs; Sales reads.
const jobsPage = (search: Record<string, string> = {}) => async () => {
  const before = process.env.JOBS;
  process.env.JOBS = "mock";
  try {
    return await (await import("@/app/app/tenants/[tenantId]/jobs/page")).default(props({}, search));
  } finally {
    if (before === undefined) delete process.env.JOBS;
    else process.env.JOBS = before;
  }
};
add({ id: "jobs-mock-needs-you", roles: ["owner"], render: jobsPage({ filter: "needs_you" }), handlers: (role) => ({ ...cons(role) }) });
add({ id: "jobs-mock-off", roles: ["owner"], render: jobsPage({ filter: "paused" }), handlers: (role) => ({ ...cons(role) }) });
add({ id: "jobs-sheet-mock", roles: ["owner", "sales"], render: jobsPage({ new: "1" }), handlers: (role) => ({ ...cons(role) }) });
add({
  id: "jobs-empty-mock",
  roles: ["owner"],
  render: async () => {
    const { JobsList } = await import("@/components/v2/app/jobs/JobsList");
    const { PageTop } = await import("@/components/v2/app/parts");
    const { wordsFor } = await import("@/i18n/app-words");
    const { parseNewJobSheet } = await import("@/lib/api/job-templates");
    const { wireNewJobSheet } = await import("@/lib/jobs/template-fixtures");
    const words = wordsFor("en", ["jobs."]);
    const never = async () => ({ ok: false as const, kind: "unavailable" as const, error: "" });
    return (
      <main>
        <PageTop title={words["jobs.page.title"] ?? "Jobs"} sub={words["jobs.page.sub"]} />
        <JobsList jobs={[]} filter="all" words={words} base={`/app/tenants/${TENANT}`} actions={null} sheet={{ actions: { plan: never, start: never, test: never, load: never }, load: { data: parseNewJobSheet(wireNewJobSheet()), lang: "en", business: "Neelambari Silks", assistant: "Asha" }, open: false }} />
      </main>
    );
  },
  handlers: (role) => ({ ...cons(role) }),
});
add({
  id: "jobs-loading-mock",
  roles: ["owner"],
  render: async () => (await import("@/app/app/tenants/[tenantId]/jobs/loading")).default(),
  handlers: (role) => ({ ...cons(role) }),
});
/** What `GET /jobs/templates` answers for a workspace of this business type: the templates of its OWN pack file, never another type's. */
const sheetOf = (id: string) => () => parseNewJobSheet({ business_type: { pack: id, name: { en: id } }, own: JSON.parse(readFileSync(join(PACKS_DIR, id, "jobs.json"), "utf8")), others: [] });
add({ id: "jobs-new-mock", roles: ["owner", "admin", "sales"], render: jobsNew(), handlers: (role) => ({ ...cons(role), getWorkspacePack: packOf(defaultPackId(), "legacy"), readNewJobSheet: sheetOf(defaultPackId()) }) });
add({ id: "jobs-new-mock-construction", roles: ["owner"], render: jobsNew(), handlers: (role) => ({ ...cons(role), getWorkspacePack: packOf(CONSTRUCTION), readNewJobSheet: sheetOf(CONSTRUCTION) }) });
add({ id: "jobs-new-mock-look-first", roles: ["owner"], render: jobsNew({ look: "followups" }), handlers: (role) => ({ ...cons(role), getWorkspacePack: packOf(defaultPackId(), "legacy"), readNewJobSheet: sheetOf(defaultPackId()) }) });
// JOBS (mock 08 part 2): the Do-Not-Call list in test mode; the Owner and an Admin add a number, only the Owner removes one, the others read
add({
  id: "do-not-call-mock",
  roles: ["owner", "admin", "sales"],
  render: async () => {
    const before = process.env.JOBS;
    process.env.JOBS = "mock";
    try {
      return await (await import("@/app/app/tenants/[tenantId]/do-not-call/page")).default(props({}));
    } finally {
      if (before === undefined) delete process.env.JOBS;
      else process.env.JOBS = before;
    }
  },
  handlers: (role) => ({ ...cons(role) }),
});
// the same list with "Show numbers that came off the list" opened (`?lifted=1`: asks with include=lifted and shows how each came off)
add({
  id: "do-not-call-mock-lifted",
  roles: ["owner"],
  render: async () => {
    const before = process.env.JOBS;
    process.env.JOBS = "mock";
    try {
      return await (await import("@/app/app/tenants/[tenantId]/do-not-call/page")).default(props({}, { lifted: "1" }));
    } finally {
      if (before === undefined) delete process.env.JOBS;
      else process.env.JOBS = before;
    }
  },
  handlers: (role) => ({ ...cons(role) }),
});
add({ id: "jobs-detail-mock", roles: ["owner", "admin", "sales"], render: jobPageOf("66666666-6666-4666-8666-666666666601"), handlers: (role) => ({ ...cons(role) }) });
add({ id: "jobs-detail-failed-mock", roles: ["owner", "sales"], render: jobPageOf("66666666-6666-4666-8666-666666666603"), handlers: (role) => ({ ...cons(role) }) });
// JOBS: the Who talks card (language, tone, voice, number, the job's own name, "Make the visits job speak Telugu"): the voice sample route is on, so each voice has its Play button; and the named visits job ("Priya") with no command
add({ id: "jobs-detail-who-mock", roles: ["owner", "sales"], render: () => withEnv({ VOICE_SAMPLE_SCREENS: "mock" }, jobPageOf("66666666-6666-4666-8666-666666666601")), handlers: (role) => ({ ...cons(role) }) });
add({ id: "jobs-detail-who-named-mock", roles: ["owner"], render: jobPageOf("66666666-6666-4666-8666-666666666605"), handlers: (role) => ({ ...cons(role) }) });
// JOBS: Chats > Templates with "Your own messages" (the builder opens from its button; the made-up list: Waiting, Approved, Needs a change); Sales has no access to this tab
add({
  id: "chats-templates-own-mock",
  roles: ["owner", "admin", "sales"],
  render: () => withEnv({ JOBS: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/chats/templates/page")).default(props({}))),
  handlers: (role) => waHandlers(role),
});
add({ id: "call-list-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/call-list/page")).default(props({})), handlers: (role) => ({ ...cons(role), getCallList: () => parseCallList(CALL_LIST_JSON) }) });
add({ id: "call-list-empty", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/call-list/page")).default(props({}, { tab: "done" })), handlers: (role) => ({ ...cons(role), getCallList: () => parseCallList({ items: [], next_cursor: null }) }) });
add({ id: "settings-fields-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "fields" })), handlers: (role) => ({ ...base(role), getWorkspacePack: packOf(CONSTRUCTION), listCustomFields: fieldsOf(CONSTRUCTION) }) });
add({ id: "settings-fields-not-saved-yet", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "fields", fieldnote: "unavailable" })), handlers: (role) => ({ ...base(role), getWorkspacePack: packOf(CONSTRUCTION), listCustomFields: () => { throw new ApiRequestError(404, "not_found", "x"); } }) });
add({ id: "customers-new-education", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/customers/new/page")).default(props({})), handlers: (role) => ({ ...base(role), getWorkspacePack: packOf(EDUCATION), listCustomFields: fieldsOf(EDUCATION) }) });
add({ id: "catalogue-new-construction", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/catalogue/new/page")).default(props({})), handlers: (role) => ({ ...base(role), getWorkspacePack: packOf(CONSTRUCTION), listCustomFields: fieldsOf(CONSTRUCTION) }) });
add({ id: "office-construction", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/ai-team/page")).default(props({})), handlers: (role) => ({ ...base(role), getAgentsStatus: () => agentsStatus(), getWorkspacePack: packOf(CONSTRUCTION) }) });
add({ id: "whatsapp-second-step", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/whatsapp/page")).default(props({})), handlers: (role) => ({ ...waHandlers(role, { configured: false, status: "none" }), listTemplates: () => parseTemplates({ templates: [] }), getAccountSecurity: SECURITY_FIRST_LEVEL }) });


// ---- building materials (job CO): the screens of a business that sells by area, weight or piece, delivers in trips and bills on credit --------------------------------------------------------------------
const cons = (role: Role): Record<string, Handler> => ({ ...base(role), getWorkspacePack: packOf(CONSTRUCTION), listCustomFields: fieldsOf(CONSTRUCTION), getCatalogueCustom: () => ({ product_type: "paver_block", size: "200x100 mm", thickness_mm: 80, colour: "grey", gst_rate_percent: 18, hsn_code: "68101990", pieces_per_area: 4.5, pieces_per_pallet: 500 }) });
const leadSide: Record<string, Handler> = { fetchLead: () => parsePage("leads", { items: [LEAD_JSON], next_cursor: null }).items[0], fetchLeadContactId: () => CONTACT, fetchContact: () => parsePage("contacts", { items: [CONTACT_JSON], next_cursor: null }).items[0], fetchCompany: () => parsePage("companies", { items: [COMPANY_JSON], next_cursor: null }).items[0] };
const materialRequirement = parseRequirementView(
  requirementJson("confirmed", {
    fields: [
      { id: "m1", line_no: 1, field_key: "product_type", value: { code: "paver_block", int_value: null, date_value: null, text: null, basis: null }, display: "paver block", certainty: "stated", state: "confirmed", conflict: false, created_via: "agent", quote: "paver blocks", quote_start: 5, quote_end: 17, decided_by: null, decided_at: null },
      { id: "m2", line_no: 1, field_key: "area", value: { code: null, int_value: 100000, date_value: null, text: null, basis: "sq_ft" }, display: "1,000 sq ft", certainty: "stated", state: "confirmed", conflict: false, created_via: "agent", quote: "1,000 sq ft", quote_start: 18, quote_end: 29, decided_by: null, decided_at: null },
      { id: "m3", line_no: null, field_key: "site_location", value: { code: null, int_value: null, date_value: null, text: "Kukatpally", basis: null }, display: "Kukatpally", certainty: "stated", state: "confirmed", conflict: false, created_via: "agent", quote: "Kukatpally", quote_start: 40, quote_end: 50, decided_by: null, decided_at: null },
      { id: "m4", line_no: null, field_key: "laying", value: { code: "no", int_value: null, date_value: null, text: null, basis: null }, display: "Laying not needed", certainty: "stated", state: "confirmed", conflict: false, created_via: "agent", quote: "no laying", quote_start: 51, quote_end: 60, decided_by: null, decided_at: null },
    ],
    confirmable: false, ready_for_quote: true, flags: [], questions: [],
  }),
);
const materialEnquiry = parseEnquiry({ id: ENQ, lead_id: LEAD, company_id: null, contact_id: null, channel: "whatsapp", received_at: "2026-10-05T10:00:00+00:00", subject: null, body: "Need paver blocks 1,000 sq ft for a driveway at Kukatpally. No laying.", truncated_from: null, created_by: null, created_at: "2026-10-05T10:01:00+00:00", archived_at: null });
const itemRead = () => parseMaterialItem(MATERIAL_ITEM_JSON);
const quoteSide2 = (extra: Record<string, Handler> = {}): Record<string, Handler> => ({ getMaterialPolicy: () => parseMaterialPolicy(MATERIAL_POLICY_JSON), listMaterialItems: () => parseMaterialItemList(MATERIAL_LIST_JSON), listMaterialQuotes: () => parseMaterialQuoteList(QUOTE_LIST_JSON), listSites: () => parseSiteList(SITE_LIST_JSON), ...leadSide, ...extra });

add({ id: "products-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/materials/page")).default(props({})), handlers: (role) => ({ ...cons(role), listMaterialItems: () => parseMaterialItemList(MATERIAL_LIST_JSON) }) });
add({ id: "product-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/materials/[itemId]/page")).default(props({ itemId: MATERIAL_ITEM_JSON.id }, { saved: "1" })), handlers: (role) => ({ ...cons(role), getMaterialItem: itemRead }) });
add({ id: "product-construction-incomplete", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/materials/[itemId]/page")).default(props({ itemId: ITEM_BARE_JSON.id })), handlers: (role) => ({ ...cons(role), getMaterialItem: () => parseMaterialItem(ITEM_BARE_JSON), getCatalogueCustom: () => ({}) }) });
add({ id: "product-edit-construction", roles: ["owner", "admin"], render: async () => (await import("@/app/app/tenants/[tenantId]/materials/[itemId]/edit/page")).default(props({ itemId: MATERIAL_ITEM_JSON.id })), handlers: (role) => ({ ...cons(role), getMaterialItem: itemRead }) });
add({ id: "quotes-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/quotes/page")).default(props({})), handlers: (role) => ({ ...cons(role), ...quoteSide2() }) });
add({ id: "quote-rules-construction", roles: ["owner", "admin"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "quotes" })), handlers: (role) => ({ ...cons(role), getMaterialPolicy: () => parseMaterialPolicy(MATERIAL_POLICY_JSON) }) });
add({ id: "quote-rules-construction-none", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "quotes" })), handlers: (role) => ({ ...cons(role), getMaterialPolicy: () => parseMaterialPolicy({ current: null, versions: [] }) }) });
const quotePage = (id: string, quote: object, roles: readonly Role[], search: Record<string, string> = {}, aal?: "aal1" | "aal2") =>
  add({ id, roles, aal, render: async () => (await import("@/app/app/tenants/[tenantId]/quotes/[quoteId]/page")).default(props({ quoteId: MATERIAL_QUOTE }, search)), handlers: (role) => ({ ...cons(role), getMaterialQuote: () => parseMaterialQuoteDetail(quote), getSite: () => parseSite(SITE_JSON), ...leadSide }) });
quotePage("quote-construction-draft", QUOTE_DETAIL_JSON, ["owner", "admin", "sales", "viewer"], { made: "1" });
quotePage("quote-construction-flagged", QUOTE_FLAGGED_JSON, ["owner", "admin"]);
quotePage("quote-construction-approved", QUOTE_APPROVED_JSON, ["owner"]);
quotePage("quote-construction-no-second-factor", QUOTE_DETAIL_JSON, ["owner"], {}, "aal1");
add({ id: "quote-construction-print", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/quotes/[quoteId]/print/page")).default(props({ quoteId: MATERIAL_QUOTE })), handlers: (role) => ({ ...cons(role), getMaterialQuote: () => parseMaterialQuoteDetail(QUOTE_APPROVED_JSON), getSite: () => parseSite(SITE_JSON), ...leadSide }) });
add({ id: "enquiry-construction-request", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/enquiries/[enquiryId]/page")).default(props({ enquiryId: ENQ }, {})), handlers: (role) => ({ ...cons(role), fetchEnquiry: () => materialEnquiry, fetchRequirement: () => materialRequirement }) });
add({ id: "enquiry-construction-quote", roles: ["owner", "sales", "viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/enquiries/[enquiryId]/quote/page")).default(props({ enquiryId: ENQ })), handlers: (role) => ({ ...cons(role), fetchEnquiry: () => materialEnquiry, fetchRequirement: () => materialRequirement, ...quoteSide2() }) });
add({ id: "enquiry-construction-no-rules", roles: ["owner", "admin"], render: async () => (await import("@/app/app/tenants/[tenantId]/enquiries/[enquiryId]/quote/page")).default(props({ enquiryId: ENQ })), handlers: (role) => ({ ...cons(role), fetchEnquiry: () => materialEnquiry, fetchRequirement: () => materialRequirement, ...quoteSide2({ getMaterialPolicy: () => parseMaterialPolicy({ current: null, versions: [] }) }) }) });

add({ id: "sites-construction", roles: ["owner", "sales", "viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/sites/page")).default(props({}, { saved: "1" })), handlers: (role) => ({ ...cons(role), listSites: () => parseSiteList(SITE_LIST_JSON), ...leadSide }) });
add({ id: "sites-construction-empty", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/sites/page")).default(props({})), handlers: (role) => ({ ...cons(role), listSites: () => parseSiteList({ items: [], next_cursor: null }) }) });
add({ id: "site-new-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/sites/new/page")).default(props({}, { company: COMPANY })), handlers: (role) => ({ ...cons(role), ...leadSide }) });
add({ id: "site-edit-construction", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/sites/[siteId]/page")).default(props({ siteId: SITE_ID })), handlers: (role) => ({ ...cons(role), getSite: () => parseSite(SITE_JSON), ...leadSide }) });

const material_order = { ...ORDER_JSON, quote_id: null, material_quote_id: MATERIAL_QUOTE, site_id: SITE_ID, state: "advance_paid" };
add({ id: "orders-construction", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/orders/page")).default(props({})), handlers: (role) => ({ ...cons(role), fetchOrders: () => parseOrderPage({ items: [material_order, { ...material_order, id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2", order_no: 8, state: "quote_approved" }], next_cursor: null }) }) });
add({ id: "order-construction-deliveries", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/orders/[orderId]/page")).default(props({ orderId: ORDER })), handlers: (role) => ({ ...cons(role), fetchOrder: () => parseOrderDetail({ ...DETAIL_JSON, ...material_order }), fetchMembers: () => parseMembers(MEMBERS_JSON), listOrderTrips: () => parseTripList(TRIP_LIST_JSON) }) });
add({ id: "trips-construction", roles: ["owner", "sales", "viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/orders/trips/page")).default(props({}, { date: "2026-10-20", saved: "1" })), handlers: (role) => ({ ...cons(role), listTrips: () => parseTripList({ items: [...TRIP_LIST_JSON.items, { ...TRIP_ON_THE_WAY_JSON, id: "d3d3d3d3-d3d3-4d3d-8d3d-d3d3d3d3d3d3", trip_no: 3, status: "problem", problem_code: "site_closed" }] }), listSites: () => parseSiteList(SITE_LIST_JSON) }) });
add({ id: "trips-construction-empty", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/orders/trips/page")).default(props({})), handlers: (role) => ({ ...cons(role), listTrips: () => parseTripList({ items: [] }), listSites: () => parseSiteList({ items: [], next_cursor: null }) }) });
add({ id: "trip-construction", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/orders/trips/[tripId]/page")).default(props({ tripId: TRIP_ID })), handlers: (role) => ({ ...cons(role), getTrip: () => parseTripDetail(TRIP_DETAIL_JSON), getSite: () => parseSite(SITE_JSON) }) });
add({ id: "challan-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/orders/trips/[tripId]/challan/page")).default(props({ tripId: TRIP_ID })), handlers: (role) => ({ ...cons(role), getChallan: () => parseChallan(CHALLAN_JSON) }) });
const planSide = (role: Role): Record<string, Handler> => ({ ...cons(role), fetchOrder: () => parseOrderDetail({ ...DETAIL_JSON, ...material_order }), getMaterialQuote: () => parseMaterialQuoteDetail(QUOTE_APPROVED_JSON), listOrderTrips: () => parseTripList({ items: [] }), getMaterialPolicy: () => parseMaterialPolicy(MATERIAL_POLICY_JSON), ...leadSide, listSites: () => parseSiteList(SITE_LIST_JSON) });
add({ id: "trip-plan-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/orders/[orderId]/trips/new/page")).default(props({ orderId: ORDER })), handlers: planSide });

add({ id: "dues-construction", roles: ["owner", "sales", "viewer"], render: async () => (await import("@/app/app/tenants/[tenantId]/dues/page")).default(props({})), handlers: (role) => ({ ...cons(role), getLedgerSummary: () => parseLedgerSummary(LEDGER_SUMMARY_JSON) }) });
add({ id: "dues-construction-empty", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/dues/page")).default(props({})), handlers: (role) => ({ ...cons(role), getLedgerSummary: () => parseLedgerSummary({ items: [], next_cursor: null }) }) });
add({ id: "dues-customer-construction", roles: ["owner", "admin", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/dues/[companyId]/page")).default(props({ companyId: LEDGER_COMPANY })), handlers: (role) => ({ ...cons(role), getLedgerStatement: () => parseLedgerStatement(STATEMENT_JSON), getLedgerEntries: () => parseLedgerEntries(ENTRIES_JSON), ...leadSide }) });
add({ id: "dues-receipt-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/dues/receipt/[entryId]/page")).default(props({ entryId: ENTRY_PAYMENT })), handlers: (role) => ({ ...cons(role), getLedgerReceipt: () => parseLedgerReceipt(RECEIPT_JSON) }) });
add({ id: "product-new-construction", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/materials/new/page")).default(props({})), handlers: (role) => ({ ...cons(role) }) });
add({ id: "announcements-education", roles: ["owner", "sales"], render: edu("announcements"), handlers: (role) => ({ ...school(role), listCampaigns: () => parseCampaignList({ items: [{ ...CAMPAIGN_JSON_EVENT }], next_cursor: null }) }) });
add({ id: "announcements-education-empty", roles: ["owner"], render: edu("announcements"), handlers: (role) => ({ ...school(role), listCampaigns: () => parseCampaignList({ items: [], next_cursor: null }) }) });
add({ id: "announcement-new-education", roles: ["owner"], render: edu("announcements/new"), handlers: (role) => ({ ...school(role), listTemplates: () => parseTemplates({ templates: [{ id: "7e000000-0000-4000-8000-000000000001", name: "parents_notice_en", language: "en", purpose: "reminder", status: "approved" }] }) }) });
const eduCampaign = (json: unknown): Record<string, Handler> => ({ getCampaign: () => parseDetail(json), listRecipients: () => parseRecipients(RECIPIENTS_JSON), listProgrammes: () => parseProgrammes(EDU.PROGRAMMES_JSON) });
add({ id: "campaign-audience-announcement-education", roles: ["owner"], render: campaignOf("audience"), handlers: (role) => ({ ...school(role), ...eduCampaign({ ...CAMPAIGN_DETAIL_JSON, ...CAMPAIGN_EVENT }) }) });
add({ id: "campaign-audience-fees-education", roles: ["owner"], render: campaignOf("audience"), handlers: (role) => ({ ...school(role), ...eduCampaign({ ...CAMPAIGN_DETAIL_JSON, kind: "fee_due" }) }) });
// "Messages to parents" (31 Dec 2026, SCHOOL_MESSAGES_SCREENS on): the hub, the simple form of an exam, the page that checks a message before it goes, one sent message (a demo says Simulated), and the older edit address
const MSG = { SCHOOL_MESSAGES_SCREENS: "1" };
const msgPage = (rest: "" | "new" | "[campaignId]" | "[campaignId]/send" | "[campaignId]/edit", query: Record<string, string> = {}) => async () => {
  const mod = await (rest === "" ? import("@/app/app/tenants/[tenantId]/announcements/page") : rest === "new" ? import("@/app/app/tenants/[tenantId]/announcements/new/page") : rest === "[campaignId]" ? import("@/app/app/tenants/[tenantId]/announcements/[campaignId]/page") : rest === "[campaignId]/send" ? import("@/app/app/tenants/[tenantId]/announcements/[campaignId]/send/page") : import("@/app/app/tenants/[tenantId]/announcements/[campaignId]/edit/page"));
  return (mod.default as (p: unknown) => Promise<ReactElement>)(props(rest.includes("campaignId") ? { campaignId: CAMPAIGN } : {}, query));
};
add({ id: "messages-hub-education", roles: ["owner", "sales"], env: MSG, render: msgPage(""), handlers: (role) => ({ ...school(role), listCampaigns: () => parseCampaignList({ items: [{ ...CAMPAIGN_JSON_EVENT }], next_cursor: null }) }) });
add({ id: "message-new-exam-education", roles: ["owner"], env: MSG, render: msgPage("new", { kind: "exam" }), handlers: (role) => ({ ...school(role), listProgrammes: () => parseProgrammes(EDU.PROGRAMMES_JSON) }) });
add({ id: "message-send-education", roles: ["owner", "sales"], env: MSG, render: msgPage("[campaignId]/send"), handlers: (role) => ({ ...school(role), getCampaign: () => parseDetail({ ...CAMPAIGN_DETAIL_JSON, ...CAMPAIGN_EVENT, status: "draft", audience_filter: { scope: "all", date: "2026-10-20" } }), getPreview: () => parsePreview(PREVIEW_JSON), ...eduReads({ listStudents: () => parseStudentList({ items: [], next_cursor: null }) }) }) });
add({ id: "message-send-education-class-gone", roles: ["owner"], env: MSG, render: msgPage("[campaignId]/send"), handlers: (role) => ({ ...school(role), getCampaign: () => parseDetail({ ...CAMPAIGN_DETAIL_JSON, ...CAMPAIGN_EVENT, status: "draft", audience_filter: { scope: "programme", programme_id: "bb000000-0000-4000-8000-0000000000ee", date: "2026-10-20" } }), getPreview: () => parsePreview(PREVIEW_JSON), ...eduReads({ listStudents: () => parseStudentList({ items: [], next_cursor: null }) }) }) });
add({ id: "message-sent-education", roles: ["owner"], env: MSG, render: msgPage("[campaignId]"), handlers: (role) => ({ ...school(role), getCampaign: () => parseDetail({ ...CAMPAIGN_DETAIL_JSON, ...CAMPAIGN_EVENT, status: "running" }), getResults: () => parseResults(RESULTS_JSON), listRecipients: () => parseRecipients(RECIPIENTS_JSON), listSimulations: () => [{ id: "5e000000-0000-4000-8000-000000000001", kind: "event", contact_id: null, contact_name: "Ravi's parent (synthetic)", language: "en", text: "Hello, the parents meeting is on 10 Oct 2026.", made_at: "2026-10-10T10:00:00Z" }] }) });
add({ id: "message-edit-education", roles: ["owner"], env: MSG, render: msgPage("[campaignId]/edit"), handlers: (role) => ({ ...school(role), ...eduCampaign({ ...CAMPAIGN_DETAIL_JSON, ...CAMPAIGN_EVENT }), listTemplates: () => parseTemplates({ templates: [] }) }) });
const reportPage = async () => (await import("@/app/app/tenants/[tenantId]/report/page")).default(props({}));
add({ id: "report-construction", roles: ["owner", "admin"], render: reportPage, handlers: (role) => ({ ...reportHandlers(role), getWorkspacePack: packOf(CONSTRUCTION), getReportCatalogue: () => parseCatalogue(RPT.CATALOGUE_CONSTRUCTION_JSON) }) });
add({ id: "report-education", roles: ["owner"], render: reportPage, handlers: (role) => ({ ...reportHandlers(role), getWorkspacePack: packOf(EDUCATION), getReportCatalogue: () => parseCatalogue(RPT.CATALOGUE_EDUCATION_JSON) }) });
const runPage = (code: string, query: Record<string, string> = {}) => async () => (await import("@/app/app/tenants/[tenantId]/report/[code]/page")).default(props({ code }, query));
const run = (catalogue: unknown, json: unknown, pack: () => unknown = packOf(CONSTRUCTION)) => (role: Role): Record<string, Handler> => ({ ...base(role), getWorkspacePack: pack as Handler, getReportCatalogue: () => parseCatalogue(catalogue), runReport: () => parseReport(json) });
add({ id: "report-run-quotes", roles: ["owner", "sales"], render: runPage("construction.quotes"), handlers: run(RPT.CATALOGUE_CONSTRUCTION_JSON, RPT.QUOTES_REPORT_JSON) });
add({ id: "report-run-revenue", roles: ["owner"], render: runPage("construction.revenue_by_product", { from: "2026-09-15", to: "2026-10-14" }), handlers: run(RPT.CATALOGUE_CONSTRUCTION_JSON, RPT.REVENUE_REPORT_JSON) });
add({ id: "report-run-trips", roles: ["owner"], render: runPage("construction.trips_per_day"), handlers: run(RPT.CATALOGUE_CONSTRUCTION_JSON, RPT.TRIPS_REPORT_JSON) });
add({ id: "report-run-dues", roles: ["owner"], render: runPage("construction.dues_ageing"), handlers: run(RPT.CATALOGUE_CONSTRUCTION_JSON, RPT.DUES_REPORT_JSON) });
add({ id: "report-run-top-customers", roles: ["admin"], render: runPage("construction.top_customers"), handlers: run(RPT.CATALOGUE_CONSTRUCTION_JSON, RPT.TOP_CUSTOMERS_REPORT_JSON) });
add({ id: "report-run-collection", roles: ["owner"], render: runPage("education.collection"), handlers: run(RPT.CATALOGUE_EDUCATION_JSON, EDU.COLLECTION_REPORT_JSON, packOf(EDUCATION)) });
add({ id: "report-run-today", roles: ["owner"], render: runPage("education.today"), handlers: run(RPT.CATALOGUE_EDUCATION_JSON, EDU.TODAY_REPORT_JSON, packOf(EDUCATION)) });
add({ id: "report-run-funnel", roles: ["admin"], render: runPage("education.funnel"), handlers: run(RPT.CATALOGUE_EDUCATION_JSON, EDU.FUNNEL_REPORT_JSON, packOf(EDUCATION)) });

// night 4: each part adds its screens under its own marker, so the branches merge without touching the same lines
// -- scenarios: tasks (web/dr-tasks)
import { vi } from "vitest";
// "Ask Vijaya to do it" (night 4, job DR part B): the API reads are answered from the fixtures below; the flag is set around each render (on = the API, mock = the cookie fake, which has nothing to show without a browser)
vi.mock("@/lib/api/tasks", async (orig) => (await import("./state")).wrap(await orig<typeof import("@/lib/api/tasks")>(), ["listTasks", "getTask", "getTaskContacts", "getTaskReport", "getTaskTemplates"]));
const TK_ID = "33333333-3333-4333-8333-333333333333";
const TK_C1 = "44444444-4444-4444-8444-444444444441";
const TK_C2 = "44444444-4444-4444-8444-444444444442";
const tkProgress = (done: number, extra: Record<string, number> = {}) => ({ total: 12, excluded: 0, waiting: 12 - done, in_progress: done < 12 ? 1 : 0, done, failed: 0, skipped: 0, reached: done, positive: Math.floor(done / 2), ...extra });
const tkPlan = (over: Record<string, unknown> = {}) => ({ calls_available: true, channel: "call", goal: "Ask each supplier today's price per bag and the delivery day.", questions: [{ key: "price_per_bag", text: "What is your price per bag today?", type: "amount" }, { key: "delivery_day", text: "Which day can you deliver?", type: "text" }], script_notes: "", message_text: null, window: { date: "2026-10-06", from_minute: 600, to_minute: 1140 }, follow_up: { kind: "whatsapp_summary", after_hours: 24 }, contacts_total: 12, contacts_sample: [{ contact_id: TK_C1, name: "Sri Venkateswara Traders" }, { contact_id: TK_C2, name: "Lakshmi Cement Depot" }], unmatched: [{ name: null, phone_last4: "3210" }], notes: [], ...over });
const tkTask = (over: Record<string, unknown> = {}) => ({ id: TK_ID, status: "planned", instruction: "Call my cement suppliers, ask the price per bag and the delivery day, and tell me the cheapest.", language: "te", template: "supplier_price_enquiry", question: null, plan: tkPlan(), estimate: { contacts: 12, calls: 12, messages: 0, minutes: 24, cost_paise: 3000, basis: "fake rates" }, cap_paise: 3600, spent_paise: 0, pause_reason: null, progress: tkProgress(0), plan_sha256: "ab".repeat(32), simulated: true, wording: "draft", created_at: "2026-10-06T04:00:00Z", approved_at: null, finished_at: null, ...over });
const tkRow = (id: string, name: string, extra: Record<string, unknown> = {}) => ({ contact_id: id, name, phone_last4: "3210", outcome: "positive", category: "interested", captured: { price_per_bag: 39500, delivery_day: "Thursday" }, transcript: [{ who: "assistant", text: "Hello, I am Vijaya, an AI assistant calling for the shop. What is your price per bag today?" }, { who: "contact", text: "It is 395 rupees a bag." }], recording_url: null, simulated: true, message_status: null, ...extra });
const tkReport = { task_id: TK_ID, status: "done", short_answer: "Cheapest: Sri Venkateswara Traders ₹395/bag, delivery Thursday", short_answer_kind: "cheapest", totals: { contacts: 12, reached: 9, positive: 4, negative: 3, unclear: 2, no_answer: 3, spent_paise: 3000 }, rows: [tkRow(TK_C1, "Sri Venkateswara Traders"), tkRow(TK_C2, "Lakshmi Cement Depot", { outcome: "no_answer", category: null, captured: null, transcript: null }), tkRow("44444444-4444-4444-8444-444444444443", "Balaji Building Supplies", { outcome: "negative", category: "not_interested", captured: null })], simulated: true, wording: "draft" };
const tkContacts = { contacts: [{ id: "55555555-5555-4555-8555-555555555551", contact_id: TK_C1, name: "Sri Venkateswara Traders", phone_last4: "3210", status: "waiting", skip_reason: null, outcome: null, outcome_category: null, captured: null, simulated: true }, { id: "55555555-5555-4555-8555-555555555552", contact_id: TK_C2, name: "Lakshmi Cement Depot", phone_last4: "1111", status: "excluded", skip_reason: null, outcome: null, outcome_category: null, captured: null, simulated: true }], next_cursor: null };
const tkTemplates = { templates: [["call_new_leads", "Call new leads", "call", null, false], ["reengage_old_leads", "Re-engage old leads", "both", null, false], ["confirm_appointments", "Confirm appointments", "both", null, false], ["collect_feedback", "Collect feedback", "both", null, false], ["supplier_price_enquiry", "Supplier price enquiry", "call", null, false], ["payment_reminder", "Payment reminder", "both", "not education", false], ["offer_invite", "Offer or event invite", "whatsapp", null, true]].map(([id, label, channel_default, needs_pack, promotional]) => ({ id, label, channel_default, needs_pack, promotional, example_instruction: `Example: ${label}` })) };
const tkParsed = async <K extends "parseTask" | "parseTaskList" | "parseTaskContacts" | "parseReport" | "parseTemplates">(fn: K, json: unknown) => (await import("@/lib/api/tasks"))[fn](json);
const withTasks = (flag: "1" | "mock" | null, page: () => Promise<ReactElement>) => async () => {
  const before = process.env.TASK_SCREENS;
  if (flag === null) delete process.env.TASK_SCREENS;
  else process.env.TASK_SCREENS = flag;
  try {
    return await page();
  } finally {
    if (before === undefined) delete process.env.TASK_SCREENS;
    else process.env.TASK_SCREENS = before;
  }
};
const tasksList = (query: Record<string, string> = {}) => async () => (await import("@/app/app/tenants/[tenantId]/tasks/page")).default(props({}, query));
const taskOne = async () => (await import("@/app/app/tenants/[tenantId]/tasks/[taskId]/page")).default(props({ taskId: TK_ID }));
const tkList = [tkTask({ id: "33333333-3333-4333-8333-333333333331", status: "running", progress: tkProgress(3), approved_at: "2026-10-06T04:30:00Z" }), tkTask({ id: "33333333-3333-4333-8333-333333333332" }), tkTask({ id: "33333333-3333-4333-8333-333333333333", status: "done", progress: tkProgress(12), approved_at: "2026-10-05T04:30:00Z", finished_at: "2026-10-05T04:45:00Z", created_at: "2026-10-05T04:00:00Z" })];
const tkHandlers = (role: Role, task: Record<string, unknown>, extra: Record<string, Handler> = {}): Record<string, Handler> => ({ ...cons(role), getTask: () => tkParsed("parseTask", task), getTaskContacts: () => tkParsed("parseTaskContacts", tkContacts), getTaskReport: () => tkParsed("parseReport", tkReport), ...extra });
add({ id: "tasks-off", roles: ["owner"], render: withTasks(null, tasksList()), handlers: (role) => cons(role) });
add({ id: "tasks-mock-empty", roles: ["owner", "viewer"], render: withTasks("mock", tasksList()), handlers: (role) => ({ ...cons(role), getTaskTemplates: () => tkParsed("parseTemplates", tkTemplates) }) });
add({ id: "tasks-list-construction", roles: ["owner", "admin", "sales", "viewer"], render: withTasks("1", tasksList()), handlers: (role) => ({ ...cons(role), listTasks: () => tkParsed("parseTaskList", tkList), getTaskTemplates: () => tkParsed("parseTemplates", tkTemplates) }) });
add({ id: "tasks-list-waiting-prefilled", roles: ["owner"], render: withTasks("1", tasksList({ tab: "waiting", new: "1", instruction: "Call my cement suppliers" })), handlers: (role) => ({ ...cons(role), listTasks: () => tkParsed("parseTaskList", tkList), getTaskTemplates: () => tkParsed("parseTemplates", tkTemplates) }) });
add({ id: "tasks-list-finished", roles: ["owner"], render: withTasks("1", tasksList({ tab: "finished" })), handlers: (role) => ({ ...cons(role), listTasks: () => tkParsed("parseTaskList", tkList), getTaskTemplates: () => tkParsed("parseTemplates", tkTemplates) }) });
add({ id: "tasks-list-education", roles: ["owner"], render: withTasks("1", tasksList()), handlers: (role) => ({ ...school(role), listTasks: () => tkParsed("parseTaskList", []), getTaskTemplates: () => tkParsed("parseTemplates", tkTemplates) }) });
add({ id: "task-planned", roles: ["owner", "admin", "viewer"], render: withTasks("1", taskOne), handlers: (role) => tkHandlers(role, tkTask({ plan: tkPlan({ message_text: "Hello, may we have your price for today?", notes: ["Promotional calls are off: WhatsApp only."] }) })) });
// 21 Dec 2026: calling a list is not available: the reason stands in place of the approve button, and the people left out are named with the reason
add({ id: "task-planned-calls-off", roles: ["owner"], render: withTasks("1", taskOne), handlers: (role) => tkHandlers(role, tkTask({ plan: tkPlan({ calls_available: false, calls_blocked_reason: "calling_not_on", consent: { callable: 12, skipped: 3, reason_counts: { no_proof_of_request: 2, weekly_limit: 1 } }, skipped_sample: [{ name: "Meena", reason: "no_proof_of_request" }] }) })) });
add({ id: "task-needs-answer", roles: ["owner"], render: withTasks("1", taskOne), handlers: (role) => tkHandlers(role, tkTask({ status: "needs_answer", plan: null, estimate: null, cap_paise: null, plan_sha256: null, question: "Who should Vijaya contact, and about what?" })) });
add({ id: "task-nobody-found", roles: ["owner", "viewer"], render: withTasks("1", taskOne), handlers: (role) => tkHandlers(role, tkTask({ template: "custom", plan: tkPlan({ contacts_total: 0, contacts_sample: [], unmatched: [], notes: ["Nobody in your contacts fits this yet. Say who, or give a list."] }) })) });
add({ id: "task-running", roles: ["owner"], render: withTasks("1", taskOne), handlers: (role) => tkHandlers(role, tkTask({ status: "running", progress: tkProgress(3), spent_paise: 750, approved_at: "2026-10-06T04:30:00Z" })) });
add({ id: "task-paused-cap", roles: ["owner", "admin"], render: withTasks("1", taskOne), handlers: (role) => tkHandlers(role, tkTask({ status: "paused", pause_reason: "cap", progress: tkProgress(4), spent_paise: 1000, cap_paise: 1000, approved_at: "2026-10-06T04:30:00Z" })) });
add({ id: "task-done-report", roles: ["owner", "viewer"], render: withTasks("1", taskOne), handlers: (role) => tkHandlers(role, tkTask({ status: "done", progress: tkProgress(12), spent_paise: 3000, approved_at: "2026-10-05T04:30:00Z", finished_at: "2026-10-05T04:45:00Z" })) });
add({ id: "task-not-found", roles: ["owner"], render: withTasks("1", taskOne), handlers: (role) => tkHandlers(role, {}, { getTask: () => { throw new ApiRequestError(404, "not_found", "x"); } }) });
// -- scenarios: import and lead sources (web/dr-leads-import)
const withLeadsFlag = (value: string | undefined, load: () => Promise<ReactElement>) => async () => {
  const before = process.env.LEADS_SCREENS;
  if (value === undefined) delete process.env.LEADS_SCREENS;
  else process.env.LEADS_SCREENS = value;
  try {
    return await load();
  } finally {
    if (before === undefined) delete process.env.LEADS_SCREENS;
    else process.env.LEADS_SCREENS = before;
  }
};
add({ id: "import-leads", render: withLeadsFlag("mock", async () => (await import("@/app/app/tenants/[tenantId]/import/page")).default(props({}))), handlers: base });
// 21 Dec 2026, people who visited: the card among the ways to add leads, and the form (the sentence is the API's own, the tick empty, no day filled in); not there while the API has the part switched off
const visitsOn = (role: Role): Record<string, Handler> => ({ ...base(role), getProfile: PROFILE_NEW, readVisitSettings: () => ({ statement: "These people visited or spoke to us and agreed to a call.", statementLanguage: "en", statementVersion: "2026-12-21", maxPeople: 200, days: 7 }) });
const visitPage = withLeadsFlag("mock", withTasks("1", async () => (await import("@/app/app/tenants/[tenantId]/visit-list/page")).default(props({}))));
add({ id: "import-leads-visits", roles: ["owner"], render: withLeadsFlag("mock", withTasks("1", async () => (await import("@/app/app/tenants/[tenantId]/import/page")).default(props({})))), handlers: visitsOn });
add({ id: "visit-list", roles: ["owner", "sales"], render: visitPage, handlers: visitsOn });
add({ id: "visit-list-off", roles: ["owner"], render: visitPage, handlers: (role) => ({ ...base(role), getProfile: PROFILE_NEW }) });
add({ id: "add-lead", render: withLeadsFlag("mock", async () => (await import("@/app/app/tenants/[tenantId]/add-lead/page")).default(props({}))), handlers: base });
add({ id: "import-leads-off", roles: ["owner"], render: withLeadsFlag(undefined, async () => (await import("@/app/app/tenants/[tenantId]/import/page")).default(props({}))), handlers: base });
add({ id: "lead-sources", render: withLeadsFlag("mock", async () => (await import("@/app/app/tenants/[tenantId]/lead-sources/page")).default(props({}))), handlers: base });
// Usage (USAGE_SCREENS=mock): the AI meters and the calls and minutes of the team
add({ id: "usage-moved", roles: ["owner"], env: { USAGE_SCREENS: "1", CREDITS_SCREENS: "1", DESIGN_V6: "1" }, render: async () => (await import("@/app/app/tenants/[tenantId]/usage/page")).default(props({})), handlers: base });
add({ id: "usage-mock", roles: ["owner", "admin"], env: { USAGE_SCREENS: "mock" }, render: async () => (await import("@/app/app/tenants/[tenantId]/usage/page")).default(props({})), handlers: base });
add({ id: "lead-source-guide", roles: ["owner", "admin"], render: withLeadsFlag("mock", async () => (await import("@/app/app/tenants/[tenantId]/lead-sources/guides/[guide]/page")).default(props({ guide: "sheet" }))), handlers: base });
// -- scenarios: top-ups (web/ds-topups)
// Night 4 F2 (TOPUP_SCREENS=mock): Settings > Plan with Usage and top-ups, and Today. The fake provider's cookie cannot be read outside a request, so every scenario shows its review default (80 percent of the minutes); the other states are in the unit tests.
const withEnv = async <T,>(vars: Record<string, string>, run: () => Promise<T>): Promise<T> => {
  const env = process.env as Record<string, string | undefined>; // (named once, so the guard on dynamic reads of process.env stays meaningful for the app code)
  const before = Object.fromEntries(Object.keys(vars).map((k) => [k, env[k]]));
  Object.assign(env, vars);
  try {
    return await run();
  } finally {
    for (const [k, v] of Object.entries(before)) {
      if (v === undefined) delete env[k];
      else env[k] = v;
    }
  }
};
// (the Plan part's own fake provider reads a cookie without a guard, so these scenarios turn only TOPUP_SCREENS on: Settings then shows just the usage and top-ups)
const TOPUP_ENV = { TOPUP_SCREENS: "mock" };
// the demo video's own page (DEMO_VIDEO, a demo workspace only): with the flag off, as everywhere but staging, it is the normal Today
add({ id: "demo-video-off", roles: ["owner", "sales"], render: async () => (await import("@/app/app/tenants/[tenantId]/demo-video/page")).default(props({})), handlers: (role) => base(role) });
add({ id: "settings-plan-topups", roles: ["owner", "admin"], render: () => withEnv(TOPUP_ENV, async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "plan" }))), handlers: (role) => ({ ...base(role), getBusinessProfile: () => ({ gstin: null, state: null }) }) });
add({ id: "today-topups", roles: ["owner", "admin"], render: () => withEnv(TOPUP_ENV, todayPage()), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(defaultPackId(), "legacy"), getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE }) });
// JOBS: Today's "Running now" in test mode (JOBS=mock): GET /jobs/today (the full Job objects: a failed job with its fix, a job a missing WhatsApp blocks); the Owner switches
add({ id: "today-jobs-mock", roles: ["owner"], render: () => withEnv({ DESIGN_V6: "1", JOBS: "mock" }, todayPage()), handlers: (role) => ({ ...todayBase(role), getWorkspacePack: packOf(defaultPackId(), "legacy"), getExampleStatus: SAMPLE_NONE, getProfile: PROFILE_DONE }) });
// -- scenarios: lead desk site (web/ds-lead-desk)
// -- scenarios: leads core (web/dr-leads)
const OUT_BATCH = "ba000000-0000-4000-8000-0000000000b1";
const OUT_CONTACT = "ca000000-0000-4000-8000-0000000000c1";
const outBatch = (status: string, progress: unknown) => parseBatchAnswer({ batch: { id: OUT_BATCH, name: "IndiaMART leads, 27 Oct (synthetic)", status, paused_reason: null, goal: "site_visit", channel: "call", language: "te", questions: ["What budget range are you comfortable with?"], message_text: null, window_days: 7, max_calls_per_day: 50, max_total_minutes: null, plan_sha256: "abc123def456", created_at: "2026-10-27T05:00:00Z", approved_at: status === "planned" ? null : "2026-10-27T05:05:00Z", finished_at: null }, plan: { count: 12, ready: 9, skipped: { no_consent: 2, stopped: 1 }, sample: [{ contact_id: OUT_CONTACT, name_masked: "Ravi K.", city: "Guntur" }], window: { from: "2026-10-27", to: "2026-11-03" }, estimated_minutes: 27, estimated_messages: 0, estimated_cost_paise: 10800, caps: { max_calls_per_day: 50, max_total_minutes: null } }, progress });
const OUT_RULE = parseOutreachRule({ id: "ca000000-0000-4000-8000-0000000000d1", source: "website_form", action: "call_within_minutes", within_minutes: 2, goal: "general", channel: "call", language: "en", questions: [], message_text: null, max_calls_per_day: 50, max_total_minutes: null, active: true, paused_reason: null, paused_at: null, approved_at: "2026-10-26T05:00:00Z", usage: { leads: 4, calls_today: 2, minutes_used: 6 } });
const OUT_HANDOFF = { id: "ca000000-0000-4000-8000-0000000000e1", lead_id: null, contact_id: OUT_CONTACT, contact_name: "Ravi K. (synthetic)", summary: "Wants to see the site on Saturday morning.", assigned_to: "11111111-1111-4111-8111-111111111111", notified_at: "2026-10-27T05:10:00Z", reminder_sent_at: null, acted_at: null };
const outreachReads = (role: Role): Record<string, Handler> => ({
  ...cons(role),
  listBatches: () => [outBatch("planned", null), outBatch("running", { total: 9, waiting: 6, done: 3, calls_made: 3, connected: 2, interested: 1, minutes_used: 9 })],
  listHandoffs: () => parseOutreachHandoffs([OUT_HANDOFF]),
  listRules: () => [OUT_RULE],
  getPolicy: () => parseOutreachPolicy({ night_call_minute: 570, max_attempts: 3, retry_gap_hours: 18, then_whatsapp: true, whatsapp_after_hours: true, handoff_reminder_minutes: 15, call_paise_per_minute: 400, hours: { days: [1, 2, 3, 4, 5, 6], from_minute: 540, to_minute: 1140, from: "assistant" }, saved: true }),
});
add({ id: "outreach-plans", roles: ["owner", "admin", "sales"], render: () => withEnv({ OUTREACH_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/outreach/page")).default(props({}))), handlers: outreachReads });
add({ id: "outreach-new", roles: ["owner", "sales"], render: () => withEnv({ OUTREACH_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/outreach/new/page")).default(props({}, { source: "indiamart", goal: "site_visit" }))), handlers: (role) => cons(role) });
add({ id: "outreach-batch-planned", roles: ["owner", "admin"], render: () => withEnv({ OUTREACH_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/outreach/batches/[batchId]/page")).default(props({ batchId: OUT_BATCH }))), handlers: (role) => ({ ...cons(role), getBatch: () => outBatch("planned", null), getBatchItems: () => parseOutreachItems({ items: [{ id: "ca000000-0000-4000-8000-0000000000f1", contact_id: OUT_CONTACT, lead_id: null, name: "Ravi K.", status: "planned", reason: null, attempts: 0, next_action: "call", next_at: null, last_result: null }], next_cursor: null }) }) });
add({ id: "outreach-batch-running", roles: ["owner"], render: () => withEnv({ OUTREACH_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/outreach/batches/[batchId]/page")).default(props({ batchId: OUT_BATCH }))), handlers: (role) => ({ ...cons(role), getBatch: () => outBatch("running", { total: 9, waiting: 6, done: 3, calls_made: 3, connected: 2, interested: 1, minutes_used: 9 }), getBatchItems: () => parseOutreachItems({ items: [], next_cursor: null }) }) });
// Today of a business type with its own pages (textiles, construction materials, schools) with NOTHING waiting and the Lead Desk parts switched on, as on staging: a lead whose source the dictionary has no word for must not break the page
const quietToday = () => parseToday({ cards: { waiting: 0, money_held_paise: 0, orders_open: 0 }, needs_you: [], recent: [] });
const DEEP_TODAY: Record<string, () => string> = { textiles: () => defaultPackId(), construction: () => CONSTRUCTION, education: () => EDUCATION };
for (const [name, packId] of Object.entries(DEEP_TODAY)) {
  add({
    id: `today-empty-${name}`,
    roles: ["owner", "admin"],
    render: () => withEnv({ LEADS_SCREENS: "1", OUTREACH_SCREENS: "1", TASK_SCREENS: "1" }, todayPage()),
    handlers: (role) => ({
      ...todayBase(role),
      getToday: quietToday,
      getWorkspacePack: () => workspacePack(packId(), "legacy"),
      getExampleStatus: SAMPLE_NONE,
      getProfile: PROFILE_DONE,
      listBatches: () => [],
      listHandoffs: () => parseOutreachHandoffs([]),
      listRules: () => [],
      listTasks: () => tkParsed("parseTaskList", []),
      listDeskLeads: () => ({ leads: [{ id: LEAD, contactId: null, name: "Meena (synthetic)", source: "whatsapp_inbound", status: "new", ownerUserId: null, createdAt: "2026-10-06T04:00:00Z", hot: false }], nextCursor: null }),
    }),
  });
}
add({
  id: "lead-report",
  roles: ["owner", "admin"],
  render: () => withEnv({ OUTREACH_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/lead-report/page")).default(props({}, { from: "2026-10-20", to: "2026-10-26" }))),
  handlers: (role) => ({ ...cons(role), getOutreachReport: () => parseOutreachReport({ from_day: "2026-10-20", to_day: "2026-10-26", by_source: [{ source: "meta_lead_ads", leads: 120, first_touch_median_seconds: 96, calls: 140, connected_rate: 61, interested_pct: 24, bookings: 14, call_cost_paise: 168000, lead_cost_paise: 1080000, cost_per_booking_paise: 89143 }, { source: "indiamart", leads: 40, first_touch_median_seconds: 45, calls: 44, connected_rate: 55, interested_pct: 30, bookings: 0, call_cost_paise: 52800, lead_cost_paise: 600000, cost_per_booking_paise: null }], total: { leads: 160, calls: 184, connected_rate: 59.5, interested_pct: 25.5, bookings: 14, call_cost_paise: 220800, lead_cost_paise: 1680000, cost_per_booking_paise: 135771 } }) }),
});
add({
  id: "lead-desk",
  render: () => withEnv({ LEADS_SCREENS: "1", OUTREACH_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/lead-desk/page")).default(props({}))),
  handlers: (role) => ({
    ...outreachReads(role),
    fetchMembers: () => [{ user_id: "11111111-1111-4111-8111-111111111111", role: "owner", display_name: "Asha (synthetic)" }, { user_id: "22222222-2222-4222-8222-222222222223", role: "sales", display_name: "Ravi (synthetic)" }],
    listDeskLeads: () => ({ leads: [{ id: LEAD, contactId: OUT_CONTACT, name: "Ravi K. (synthetic)", source: "meta_lead_ads", status: "new", ownerUserId: null, createdAt: "2026-10-27T05:00:00Z", hot: false }, { id: "ca000000-0000-4000-8000-0000000000a2", contactId: null, name: "Anitha R. (synthetic)", source: "indiamart", status: "contacted", ownerUserId: "22222222-2222-4222-8222-222222222223", createdAt: "2026-10-26T05:00:00Z", hot: false }], nextCursor: null }),
  }),
});
for (const step of [1, 2, 3, 4, 5, 6]) {
  add({
    id: `lead-setup-step-${step}`,
    roles: step === 1 ? ["owner", "admin"] : ["owner"],
    render: () => withEnv({ LEADS_SCREENS: "mock", ASSISTANT_SCREENS: "mock", OUTREACH_SCREENS: "off" }, async () => (await import("@/app/app/tenants/[tenantId]/lead-setup/page")).default(props({}, { step: String(step) }))),
    handlers: (role) => cons(role),
  });
}


// the assistant does the work (C2, ASSISTANT_WORK_SCREENS=mock): Settings > Activity with its example entries (Owner with Undo, Admin without), and the fixture-only preview of the chat's work cards
const WORK_ENV = { ASSISTANT_WORK_SCREENS: "mock" };
add({ id: "settings-activity", roles: ["owner", "admin"], render: () => withEnv(WORK_ENV, async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "activity" }))), handlers: (role) => base(role) });
add({ id: "settings-activity-today", roles: ["owner"], render: () => withEnv(WORK_ENV, async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "activity", range: "today" }))), handlers: (role) => base(role) });
add({ id: "assistant-work-preview", roles: ["owner"], render: () => withEnv(WORK_ENV, async () => (await import("@/app/app/tenants/[tenantId]/assistant-work-preview/page")).default(props({}))), handlers: (role) => base(role) });

// ---- design system v6 pages (C2, DESIGN_V6=1): the Leads, Campaigns, Reports, Catalogue, Phone numbers and Billing pages --------------------------------------------------
const V6_ENV = { DESIGN_V6: "1" };
const deskLead = (id: string, name: string, source: string, status: "new" | "contacted" | "qualified" | "disqualified", createdAt: string, extra: Record<string, unknown> = {}) => ({ id, contactId: null, name, source, status, ownerUserId: null, createdAt, hot: false, isNew: status === "new", ...extra });
const V6_LEADS = [
  deskLead(LEAD, "Ravi K. (synthetic)", "meta_lead_ads", "new", "2026-10-05T04:00:00Z"),
  deskLead("ca000000-0000-4000-8000-0000000000a2", "Anitha R. (synthetic)", "indiamart", "contacted", "2026-10-04T04:00:00Z"),
  deskLead("ca000000-0000-4000-8000-0000000000a3", "Kiran P. (synthetic)", "website_form", "qualified", "2026-10-03T04:00:00Z"),
  deskLead("ca000000-0000-4000-8000-0000000000a4", "Suresh B. (synthetic)", "justdial", "disqualified", "2026-10-02T04:00:00Z"),
];
const leadsV6Reads = (role: Role): Record<string, Handler> => ({
  ...outreachReads(role),
  ...finderHandlers(LF.AVAILABLE, [LF.PROSPECT, LF.PROSPECT_QUALIFIED])(role),
  listDeskLeads: () => ({ leads: V6_LEADS, nextCursor: null }),
  listVisits: () => ({ from: "2026-08-22", to: "2026-10-22", items: [parseVisitFixture(visitJson({ lead_id: V6_LEADS[2].id, status: "booked", date: "2026-10-08", starts_at: "2026-10-08T05:30:00Z", ends_at: "2026-10-08T06:00:00Z" }))] }),
  getTouches: () => ({ items: [{ at: "2026-10-05T04:00:00Z", kind: "first" as const, source: "meta_lead_ads", message: null }, { at: "2026-10-05T09:00:00Z", kind: "repeat" as const, source: "indiamart", message: null }], flags: [] }),
});
// (the Leads page draws its leads as a part that is read after the page's heading went out: its flags stay on until the text is taken, `env`, not only while the page is made)
const LEADS_V6_ENV = { ...V6_ENV, LEADS_SCREENS: "1", OUTREACH_SCREENS: "1" };
const leadsV6Page = (search: Record<string, string>) => async () => (await import("@/app/app/tenants/[tenantId]/lead-desk/page")).default(props({}, search));
add({ id: "leads-v6", env: LEADS_V6_ENV, render: leadsV6Page({}), handlers: leadsV6Reads });
add({ id: "leads-v6-open", env: LEADS_V6_ENV, roles: ["owner", "sales"], render: leadsV6Page({ open: `l-${LEAD}` }), handlers: leadsV6Reads });
add({ id: "leads-v6-visit-chip", env: LEADS_V6_ENV, roles: ["owner"], render: leadsV6Page({ chip: "visit_booked" }), handlers: leadsV6Reads });
add({ id: "leads-v6-empty", env: LEADS_V6_ENV, roles: ["owner", "viewer"], render: leadsV6Page({}), handlers: (role) => ({ ...outreachReads(role), ...finderHandlers(null, [])(role), listDeskLeads: () => ({ leads: [], nextCursor: null }), listVisits: () => ({ from: "2026-08-22", to: "2026-10-22", items: [] }) }) });
add({ id: "leads-v6-mock", env: { ...V6_ENV, LEADS_SCREENS: "mock", OUTREACH_SCREENS: "off" }, roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/lead-desk/page")).default(props({})), handlers: (role) => base(role) });
const V6_OUTREACH_REPORT = () => parseOutreachReport({ from_day: "2026-10-05", to_day: "2026-10-06", by_source: [{ source: "meta_lead_ads", leads: 120, first_touch_median_seconds: 96, calls: 140, connected_rate: 61, interested_pct: 24, bookings: 14, call_cost_paise: 168000, lead_cost_paise: 1080000, cost_per_booking_paise: 89143 }, { source: "indiamart", leads: 40, first_touch_median_seconds: 45, calls: 44, connected_rate: 55, interested_pct: 30, bookings: 0, call_cost_paise: 52800, lead_cost_paise: 600000, cost_per_booking_paise: null }], total: { leads: 160, calls: 184, connected_rate: 59.5, interested_pct: 25.5, bookings: 14, call_cost_paise: 220800, lead_cost_paise: 1680000, cost_per_booking_paise: 135771 } });
const reportsV6Page = (search: Record<string, string> = {}) => () => withEnv({ ...V6_ENV, OUTREACH_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/report/page")).default(props({}, search)));
// the day-by-day reads of the approved Reports page: leads by day and source, visits (one bought, with its order), the orders, the calls (six incoming on one Saturday evening)
const V6R_ORDER = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb7";
const V6R_VISIT = (id: string, over: Record<string, unknown>) => parseVisitFixture(visitJson({ id, ...over }));
const reportsV6Reads = (role: Role): Record<string, Handler> => ({
  ...reportHandlers(role),
  getOutreachReport: V6_OUTREACH_REPORT,
  fetchQuotes: () => [parseQuoteSummary(SUMMARY_JSON)],
  listLeadArrivals: () => ({ rows: [{ createdAt: "2026-10-06T03:00:00Z", source: "meta_lead_ads" }, { createdAt: "2026-10-05T05:00:00Z", source: "indiamart" }, { createdAt: "2026-10-05T07:00:00Z", source: "meta_lead_ads" }, { createdAt: "2026-10-02T05:00:00Z", source: "website_form" }, { createdAt: "2026-09-30T05:00:00Z", source: "meta_lead_ads" }, { createdAt: "2026-09-18T05:00:00Z", source: "indiamart" }], nextCursor: null }),
  listVisits: () => ({ from: "2026-09-09", to: "2026-10-06", items: [V6R_VISIT("c1111111-1111-4111-8111-111111111111", { date: "2026-10-02", starts_at: "2026-10-02T05:00:00Z", ends_at: "2026-10-02T05:30:00Z", status: "booked" }), V6R_VISIT("c2222222-2222-4222-8222-222222222222", { date: "2026-10-05", starts_at: "2026-10-05T05:00:00Z", ends_at: "2026-10-05T05:30:00Z", status: "completed", outcome: "bought", order_id: V6R_ORDER }), V6R_VISIT("c3333333-3333-4333-8333-333333333333", { date: "2026-09-18", starts_at: "2026-09-18T05:00:00Z", ends_at: "2026-09-18T05:30:00Z", status: "booked" })] }),
  fetchOrders: () => parseOrderPage({ items: [{ ...ORDER_JSON, id: V6R_ORDER, order_total_paise: 24_000_000 }], next_cursor: null }),
  listCalls: async () => (await callsModule()).parseCallsPage({ items: Array.from({ length: 6 }, (_, i) => ({ ...CALL_ROW, id: `99999999-9999-4999-8999-99999999994${i}`, direction: "inbound", created_at: "2026-10-03T12:00:00Z", cost_paise: 500, lead_id: null })), next_cursor: null, poll_after_s: 5 }),
});
add({ id: "reports-v6", roles: ["owner", "sales"], render: reportsV6Page(), handlers: reportsV6Reads }); // the address leads to Performance
add({ id: "reports-v6-today", roles: ["owner"], render: reportsV6Page({ range: "today" }), handlers: reportsV6Reads });
add({ id: "lead-report-v6-moved", roles: ["owner"], render: () => withEnv({ ...V6_ENV, OUTREACH_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/lead-report/page")).default(props({}))), handlers: (role) => cons(role) });
// campaigns (design system v6): the lists of Lead Desk as cards (plan cards with the test estimate, progress, Pause), and the reminder campaigns of a business type with their results
const outreachV6 = (extra: Record<string, string> = {}) => () => withEnv({ ...V6_ENV, OUTREACH_SCREENS: "1", ...extra }, async () => (await import("@/app/app/tenants/[tenantId]/outreach/page")).default(props({})));
add({ id: "campaigns-v6-lists", roles: ["owner", "admin", "sales"], render: outreachV6({ BALANCE_SCREENS: "mock" }), handlers: outreachReads });
add({ id: "campaigns-v6-lists-plan-numbers", roles: ["owner"], render: outreachV6(), handlers: outreachReads });
add({ id: "campaigns-v6-rules", roles: ["owner", "admin", "sales"], render: () => withEnv({ ...V6_ENV, OUTREACH_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/outreach/rules/page")).default(props({}))), handlers: outreachReads });
// JOBS (the simplicity pass, owner 19 Nov): the same Rules page with JOBS on: each standing rule is one sentence with the choice inside and a switch, the calling hours and tries are sentences, the rest sits under More choices
// 21 Dec 2026, "give your OK" of a new team member: the rule's form is open and filled in; it says when no lead source is connected, and who may approve
const rulesFromPlan = (id: string, roles: Role[], query: Record<string, string>, over: Record<string, Handler>) =>
  add({ id, roles, render: () => withEnv({ ...V6_ENV, OUTREACH_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/outreach/rules/page")).default(props({}, { all: "1", add: "1", ...query }))), handlers: (role) => ({ ...outreachReads(role), listRules: () => [], ...over }) });
rulesFromPlan("rules-from-plan", ["owner", "admin"], { plan: "p-1" }, { readPlan: () => ({ rule: { sources: ["website_form"], source: "website_form", withinMinutes: 0, goal: "quote", channel: "call", language: "te", questions: ["Which size do you need?"], hours: { fromMinute: 540, toMinute: 1140 }, askedHours: { fromMinute: 600, toMinute: 1260 } } }) });
rulesFromPlan("rules-from-plan-no-source", ["owner"], {}, {});
add({ id: "retailers-search-waits", roles: ["owner"], render: () => withEnv({ APP_V4: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/retailers/page")).default(props({}, { search: LF.SEARCH_PLANNED.id }))), handlers: (role) => ({ ...finderHandlers(LF.AVAILABLE, [LF.PROSPECT_LOW])(role), listSearches: () => [], getSearch: async () => (await import("@/lib/api/lead-finder")).parseSearch(LF.SEARCH_PLANNED) }) });
add({ id: "jobs-rules-simple", roles: ["owner", "admin", "sales"], render: () => withEnv({ ...V6_ENV, OUTREACH_SCREENS: "1", JOBS: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/outreach/rules/page")).default(props({}, { all: "1" }))), handlers: outreachReads });
// JOBS (the simplicity pass): the call settings of Train how it talks > Rules as sentences with the choice inside, "What it will do:" and More choices
add({ id: "jobs-rules-call-settings", roles: ["owner", "admin"], render: () => withEnv({ ...MYA_ENV, JOBS: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/ai-team/training/page")).default(props({}, { section: "rules" }))), handlers: (role) => myaHandlers(role) });
const MC_ROWS = [
  { contact_id: "ca000000-0000-4000-8000-0000000000c1", name: "Ramesh K.", phone: null, state: "granted", at: "2026-11-16T09:30:00Z", via: "owner_recorded", by: "Meena", note: "said yes in shop", stopped: false },
  { contact_id: "ca000000-0000-4000-8000-0000000000c2", name: "Padmaja Naidu", phone: null, state: "unknown", at: null, via: null, by: null, note: null, stopped: false },
  { contact_id: "ca000000-0000-4000-8000-0000000000c3", name: "Vani Gowda", phone: null, state: "withdrawn", at: "2026-11-15T09:30:00Z", via: "stop_button", by: null, note: null, stopped: true },
];
const offersPage = () => withEnv({ OFFER_SCREENS: "1" }, async () => (await import("@/app/app/tenants/[tenantId]/marketing-consent/page")).default(props({}, {})));
add({ id: "marketing-consent", roles: ["owner", "admin", "sales"], render: offersPage, handlers: (role) => ({ ...cons(role), listMarketingConsent: () => parseMarketingConsent({ items: MC_ROWS, counts: { granted: 1, unknown: 317, withdrawn: 1 }, next_cursor: null }) }) });
add({ id: "marketing-consent-empty", roles: ["owner"], render: offersPage, handlers: (role) => ({ ...cons(role), listMarketingConsent: () => parseMarketingConsent({ items: [], counts: { granted: 0, unknown: 0, withdrawn: 0 }, next_cursor: null }) }) });
add({ id: "marketing-consent-unreadable", roles: ["owner"], render: offersPage, handlers: (role) => ({ ...cons(role), listMarketingConsent: () => { throw new ApiRequestError(503, "api_unreachable", "x"); } }) });
add({ id: "campaigns-v6-lists-empty", roles: ["owner"], render: outreachV6(), handlers: (role) => ({ ...outreachReads(role), listBatches: () => [] }) });
add({ id: "campaigns-v6-lists-unreadable", roles: ["owner"], render: outreachV6(), handlers: (role) => ({ ...outreachReads(role), listBatches: () => { throw new ApiRequestError(503, "api_unreachable", "x"); } }) });
add({ id: "campaigns-v6-reminders", roles: ["owner", "sales", "viewer"], render: () => withEnv(V6_ENV, campaignsPage), handlers: (role) => ({ ...cons(role), listCampaigns: () => parseCampaignList(LIST_JSON), getResults: () => parseResults(RESULTS_JSON) }) });
add({ id: "campaigns-v6-reminders-empty", roles: ["owner"], render: () => withEnv(V6_ENV, async () => (await import("@/app/app/tenants/[tenantId]/campaigns/page")).default(props({}))), handlers: (role) => ({ ...cons(role), listCampaigns: () => parseCampaignList({ items: [], next_cursor: null }) }) });
// billing (design system v6): the plan, the balance in rupees, Add money and the invoices (TEST data in mock mode); the old plan picker stays at /plans
const billingV6 = (extra: Record<string, string>) => () => withEnv({ ...V6_ENV, ...extra }, async () => (await import("@/app/app/tenants/[tenantId]/billing/page")).default(props({})));
add({ id: "billing-v6", roles: ["owner", "admin", "sales"], render: billingV6({ BALANCE_SCREENS: "mock" }), handlers: (role) => base(role) });
add({ id: "billing-v6-unavailable", roles: ["owner"], render: billingV6({}), handlers: (role) => base(role) });
// billing v2 (BILLING_V2=mock, owner's final pricing 19 Nov): ONE wallet, a usage line per feature, limits, 80% and 100% warnings, the upgrade hint, numbers on demand; made-up usage marked "Preview"
const billingV2 = (demo: string | null) => () => withEnv({ ...V6_ENV, BILLING_V2: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/billing/page")).default(props({}, demo ? { demo } : {})));
add({ id: "billing-v2-mock", roles: ["owner", "admin", "sales"], render: billingV2(null), handlers: (role) => base(role) });
add({ id: "billing-v2-low80", roles: ["owner"], render: billingV2("low80"), handlers: (role) => base(role) });
add({ id: "billing-v2-full100", roles: ["owner"], render: billingV2("full100"), handlers: (role) => base(role) });
add({ id: "billing-v2-over-limit", roles: ["owner"], render: billingV2("over"), handlers: (role) => base(role) });
add({ id: "billing-v2-upgrade-hint", roles: ["owner"], render: billingV2("upgrade"), handlers: (role) => base(role) });
add({ id: "billing-v2-numbers", roles: ["owner", "admin"], render: billingV2("numbers"), handlers: (role) => base(role) });
// phone numbers (design system v6): the status card, then the test screen's panel; without the test screen the page shows its next step
// the registration card in each state (no JOBS or other flag: it stands on the API's own answer): Owner sends, Admin reads
// catalogue (design system v6): the page header, an Edit link on each saree, the drafts line, the next step of an empty catalogue, and the editor's one main button
add({ id: "catalogue-v6", roles: ["owner", "sales"], render: () => withEnv(V6_ENV, async () => (await cataloguePage())(props({}, {}))), handlers: catalogueHandlers });
add({ id: "catalogue-v6-empty", roles: ["owner"], render: () => withEnv(V6_ENV, async () => (await cataloguePage())(props({}, {}))), handlers: (role) => ({ ...base(role), listCatalogueItems: () => parseItemPage(pageJson([])) }) });
add({ id: "catalogue-v6-edit", roles: ["owner"], render: () => withEnv(V6_ENV, async () => (await import("@/app/app/tenants/[tenantId]/catalogue/[itemId]/edit/page")).default(props({ itemId: ITEM_A }, {}))), handlers: catalogueHandlers });
// -- scenarios: my assistant (design system v6, DESIGN_V6; ASSISTANT_STATUS, TEACH_SCREENS and the parts of Settings it reuses, all in their made-up mode)
const MYA_ENV = { DESIGN_V6: "1", ASSISTANT_STATUS: "mock", TEACH_SCREENS: "mock", ABOUT_BUSINESS_SCREENS: "mock", LEADS_SCREENS: "mock", VOICE_PICKER_SCREENS: "mock", VOICE_SAMPLE_SCREENS: "mock", AUTO_REPLY_SCREENS: "mock", CALL_SETTINGS_SCREENS: "mock", CALL_SCREENS: "mock" };
const myaHandlers = (role: Role) => ({ ...base(role), getWorkspaceProfile: () => parseWorkspaceProfile({ name: "Demo Silks (synthetic)", type: "textiles", type_name: "Textiles", type_label: null, city: "Guntur", phone: "+00 000 000 0001", languages: ["te", "en"], logo_url: null, name_used_in: ["menu_header"], updated_at: null }) });
// One row (owner, 18 Nov 2026): Overview (/my-assistant, the status card) and, inside Train how it talks (/ai-team/training?section=), Knowledge, Voice & tone, Rules and Practice. The scenario ids keep their names.
for (const tab of ["knowledge", "voice", "rules", "practice", "golive"] as const) {
  add({
    id: `my-assistant-${tab}`,
    roles: ["owner", "admin", "sales"],
    render: () => withEnv(MYA_ENV, async () => tab === "golive" ? (await import("@/app/app/tenants/[tenantId]/my-assistant/page")).default(props({}, {})) : (await import("@/app/app/tenants/[tenantId]/ai-team/training/page")).default(props({}, tab === "knowledge" ? {} : { section: tab }))),
    handlers: myaHandlers,
  });
}
// Voice & tone (owner, 20 Nov 2026): the voice card ("Your assistant's voice": named voices per language, three tones with an example, the background, the AI switch, the test call), then the greeting in one box and More choices; the talk training and "How your assistant speaks" in their made-up modes
const VOICE_CARD_ENV = { ...MYA_ENV, TALK_TRAINING_SCREENS: "1", SPEAKS_PANEL_SCREENS: "mock", OPENING_LINE_SCREENS: "mock", APP_V4: "1", TEST_CALL_SCREENS: "1" };
const TALK_DOC = { greeting: {}, address: "plain", questions: ["What is the saree for?"], never_say: ["guaranteed"], objections: [{ hears: "Too costly", answer: "We have sarees in many ranges." }], examples: [], say_like: [], introduce_as: { kind: "business", text: null } };
const talkTrainingRead = () => ({ training: TALK_DOC, defaults: { ...TALK_DOC, greeting: { te: "నమస్కారం {customer} గారూ, నేను {assistant}, {business} {agent_role}. ఒక్క నిమిషం మాట్లాడొచ్చా?", en: "Hello {customer}, this is {assistant}, the {agent_role} of {business}. Do you have a minute?" } }, saved: false, rules: ["Always says it is an AI assistant."], updated_at: null });
add({ id: "my-assistant-voice-card", roles: ["owner", "admin"], render: () => withEnv(VOICE_CARD_ENV, async () => (await import("@/app/app/tenants/[tenantId]/ai-team/training/page")).default(props({}, { section: "voice" }))), handlers: (role) => ({ ...myaHandlers(role), getTalkTraining: async () => (await import("@/lib/api/talk-training")).parseTalkTraining(talkTrainingRead()) }) });
// Introduce as moved to Place a test call (the saved setting, above the form)
add({
  id: "phone-call-test-introduce",
  roles: ["owner"],
  env: { APP_V4: "1", TEST_CALL_SCREENS: "1", TALK_TRAINING_SCREENS: "1", SPEAKS_PANEL_SCREENS: "mock" },
  render: async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}, { test: "1" })),
  handlers: (role) => ({ ...base(role), listTestNumbers: async () => ({ defaultIntroduceAs: null, items: [{ id: "a1b2c3d4e5f60718", masked: "+91 ••••• 90129", label: null }] }), getTalkTraining: async () => (await import("@/lib/api/talk-training")).parseTalkTraining(talkTrainingRead()) }),
});
// "How it talks to you" (owner item G, OWNER_TALK_PREFS=mock): the Voice & tone tab gets its second, per-person part (the choices sit in a cookie; the samples show only their words)
add({ id: "my-assistant-voice-talk-to-you", roles: ["owner"], render: () => withEnv({ ...MYA_ENV, OWNER_TALK_PREFS: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/ai-team/training/page")).default(props({}, { section: "voice" }))), handlers: myaHandlers });
// no status (the flag off): the page and the tabs still work, and the Go live tab says the status is not available
add({ id: "my-assistant-no-status", roles: ["owner"], render: () => withEnv({ ...MYA_ENV, ASSISTANT_STATUS: "" }, async () => (await import("@/app/app/tenants/[tenantId]/my-assistant/page")).default(props({}, {}))), handlers: myaHandlers });
// nothing of the reused parts is switched on: every tab shows its empty state with the next step
add({ id: "my-assistant-nothing-on", roles: ["owner"], render: () => withEnv({ DESIGN_V6: "1", ASSISTANT_STATUS: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/ai-team/training/page")).default(props({}, {}))), handlers: (role) => base(role) });
// ---- design system v6 (DESIGN_V6): the Calls page and the Chats page (calls-chats slice) -----------------------------------------------------------------
const V6 = { DESIGN_V6: "1", TEACH_SCREENS: "mock", CHAT_ASSISTANT_SWITCH: "mock" };
const V6_LIVE = "99999999-9999-4999-8999-999999999932";
const V6_QUOTE_ROW = { kind: "quote", at: "2026-10-05T09:00:00Z", text: "Quote 12", target: { type: "quote", id: "99999999-9999-4999-8999-999999999912" }, detail: { status: "draft", total_paise: 4_800_000 } };
const v6Calls = (role: Role, extra: Record<string, unknown> = {}, items?: unknown[]) => ({
  ...base(role),
  // the panel shows the live call (or the newest) by default
  getCall: () => v6CallDetail(role, { id: V6_LIVE, live: true, state: "in_progress", answered_at: "2026-10-06T04:50:00Z", elapsed_s: 42, outcome: null, category: null, summary_short: null, summary: null }),
  // IA step 2: the tabs' counts (C1's GET /calls/counts)
  getCallCounts: async () => (await callsModule()).parseCallCounts({ buckets: { all: 4, incoming: 2, outgoing: 2, missed: 1, test: 1, other: 2 }, statuses: { completed: 1, transferred: 0, no_answer: 1, rejected: 1, spam: 0, live: 1 } }),
  listCalls: async () =>
    (await callsModule()).parseCallsPage({
      items: items ?? [
        { ...CALL_ROW, id: V6_LIVE, live: true, state: "in_progress", answered_at: "2026-10-06T04:50:00Z", elapsed_s: 42, outcome: null, category: null, summary_short: null, who: "Ravi Kumar (synthetic)" },
        { ...CALL_ROW, outcome_sentence: "Booked a Saturday visit for 20 Kanchi silk sarees.", cost_paise: 450, line: { id: "l1", label: "Main line" } },
        { ...CALL_ROW, id: "99999999-9999-4999-8999-999999999934", state: "no_answer", outcome: null, category: null, summary_short: null, elapsed_s: 0, who: "Sita (synthetic)", direction: "outbound" },
        { ...CALL_ROW, id: "99999999-9999-4999-8999-999999999933", state: "refused", refuse_reason: "outside_hours", outcome: null, category: null, summary_short: null, elapsed_s: 0, lead_id: null },
      ],
      next_cursor: null,
      poll_after_s: 5,
    }),
  ...extra,
});
const v6CallDetail = async (role: Role, over: Record<string, unknown> = {}) =>
  (await callsModule()).parseCallDetail({ ...CALL_ROW, summary: "Priya wants 20 Kanchi silk sarees for a wedding on 2 November and will visit on Saturday.", captured: { saree: "Kanchi silk", quantity: "20", visit_day: "Saturday" }, transcript: role === "sales" ? null : [{ who: "assistant", text: "Namaste! I am the AI assistant of Demo Silks.", t: 1 }, { who: "caller", text: "అవును, పెళ్లి కోసం కంచి పట్టు చీరలు కావాలి.", t: 5, text_en: "Yes, I want Kanchi silk sarees for a wedding." }, { who: "assistant", text: "We are open from 10 am to 8 pm.", t: 9 }], correction: null, ...over }, String(over.id ?? CALL_ID));
add({ id: "v6-calls", roles: ["owner", "sales"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}))), handlers: (role) => v6Calls(role) as never });
add({ id: "v6-calls-filtered", roles: ["owner"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}, { status: "no_answer", q: "sita" }))), handlers: (role) => v6Calls(role) as never });
add({ id: "v6-calls-empty", roles: ["owner"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}))), handlers: (role) => v6Calls(role, {}, []) as never });
add({ id: "v6-calls-missed-tab", roles: ["owner"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}, { bucket: "missed" }))), handlers: (role) => v6Calls(role, {}, [{ ...CALL_ROW, id: "99999999-9999-4999-8999-999999999934", state: "no_answer", outcome: null, category: null, summary_short: null, elapsed_s: 0, who: "Sita (synthetic)" }]) as never });
add({ id: "v6-calls-no-counts", roles: ["owner"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}))), handlers: (role) => v6Calls(role, { getCallCounts: () => { throw new ApiRequestError(404, "not_found", "x"); } }) as never });
add({ id: "v6-calls-unreadable", roles: ["owner"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}))), handlers: (role) => ({ ...base(role), listCalls: () => { throw new ApiRequestError(429, "rate_limited", "x", undefined, undefined, 30); } }) });
add({
  id: "v6-call",
  roles: ["owner", "sales"],
  render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/calls/[callId]/page")).default(props({ callId: CALL_ID }))),
  handlers: (role) => ({ ...v6Calls(role), getCall: () => v6CallDetail(role), fetchTimeline: async () => (await import("@/lib/api/customer-timeline")).parseTimeline({ items: [V6_QUOTE_ROW], next_before: null }) }) as never,
});
add({
  id: "v6-call-live",
  roles: ["owner"],
  render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/calls/[callId]/page")).default(props({ callId: V6_LIVE }))),
  handlers: (role) => ({ ...v6Calls(role), getCall: () => v6CallDetail(role, { id: V6_LIVE, live: true, state: "in_progress", answered_at: "2026-10-06T04:50:00Z", elapsed_s: 42, outcome: null, category: null, summary_short: null, summary: null }) }) as never,
});
const V6_CHATS = parseConversationPage({
  conversations: [
    { lead_id: LEAD_ID, name: "Ravi Kumar", company: null, last_at: "2026-10-06T03:30:00Z", last_direction: "in", preview: "Do you have red sarees?", window_open: true, window_expires_at: null, unread: true, stopped: false },
    { lead_id: "33333333-aaaa-4aaa-8aaa-000000000002", name: "Asha Rao", company: null, last_at: "2026-10-05T03:30:00Z", last_direction: "out", preview: "Thank you, see you soon.", window_open: true, window_expires_at: null, unread: false, stopped: false, handled_by: "assistant" },
    { lead_id: "33333333-aaaa-4aaa-8aaa-000000000003", name: "Meena Devi", company: null, last_at: "2026-10-04T03:30:00Z", last_direction: "out", preview: "See you on Saturday.", window_open: false, window_expires_at: null, unread: false, stopped: false, handled_by: "owner", outcome: "visit_booked" },
  ],
  next_before: null,
});
const V6_WAITING = { ...(PRICE_JSON as Record<string, unknown>), id: "44444444-aaaa-4aaa-8aaa-000000000003", lead_id: LEAD_ID, language: "en", text: "Yes, we have red sarees. The price is 4,500 each.", media: [{ photo_id: "55555555-aaaa-4aaa-8aaa-000000000001", position: 1, thumb_url: null }] };
const v6ChatHandlers = (role: Role) => ({
  ...base(role),
  getWhatsappAccount: () => parseAccount(WA_ACCOUNT),
  listConversations: () => V6_CHATS,
  listOutboxApprovals: async () => parseOutboxPage(outboxPage([V6_WAITING])),
  getThread: () => parseThread(THREAD),
  fetchCustomerHead: async () => (await import("@/lib/api/customer-timeline")).parseCustomerHead({ status: "new", display_name: "Ravi Kumar", source: "whatsapp", profile: { need: "Do you have red Kanchi silk sarees?", product: "Red Kanchi silk sarees", quantity: "20", budget: "8,000 each", timeline: "Wedding on 2 December" } }),
  fetchTimeline: async () => (await import("@/lib/api/customer-timeline")).parseTimeline(CUSTOMER_TIMELINE),
});
add({ id: "v6-chats", roles: ["owner", "sales"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/chats/page")).default(props({}, {}))), handlers: (role) => v6ChatHandlers(role) as never });
add({ id: "v6-chats-needs-you", roles: ["owner"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/chats/page")).default(props({}, { filter: "needs_you" }))), handlers: (role) => v6ChatHandlers(role) as never });
add({ id: "v6-chats-empty", roles: ["owner"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/chats/page")).default(props({}, {}))), handlers: (role) => ({ ...base(role), listConversations: () => parseConversationPage({ conversations: [], next_before: null }), listOutboxApprovals: async () => parseOutboxPage(outboxPage([])) }) as never });
add({ id: "v6-chat", roles: ["owner", "sales"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/chats/[leadId]/page")).default(props({ leadId: LEAD_ID }, {}))), handlers: (role) => v6ChatHandlers(role) as never });
// "Is this a customer?" (C1 #1719): a new chat on a number also used for family and friends; the Owner sees Yes and Not a customer, Sales only Yes and the line that the owner can say no
add({ id: "v6-chat-customer-ask", roles: ["owner", "sales"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/chats/[leadId]/page")).default(props({ leadId: LEAD_ID }, {}))), handlers: (role) => ({ ...v6ChatHandlers(role), getThread: () => parseThread({ ...THREAD, customer_check: "ask" }) }) as never });
add({ id: "v6-chat-card", roles: ["owner"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/chats/[leadId]/page")).default(props({ leadId: LEAD_ID }, { card: "1" }))), handlers: (role) => v6ChatHandlers(role) as never });
// WhatsApp is not connected (owner, 23 Dec 2026): said above the box before anyone types; and the photos of a chat: ours as pictures, a customer's as a plain line
const THREAD_PHOTOS = { ...THREAD, items: [{ ...THREAD.items[1], text: "The red one.", photos: 2, media: [1, 2].map((n) => ({ position: n, thumb_url: `https://img.example.test/${n}_t.jpg`, url: `https://img.example.test/${n}.jpg` })) }, { ...THREAD.items[2], text: "[image]" }] };
add({ id: "v6-chat-not-connected", roles: ["owner"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/chats/[leadId]/page")).default(props({ leadId: LEAD_ID }, {}))), handlers: (role) => ({ ...v6ChatHandlers(role), getWhatsappAccount: () => parseAccount({ configured: false }) }) as never });
add({ id: "v6-chat-photos", roles: ["owner"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/chats/[leadId]/page")).default(props({ leadId: LEAD_ID }, {}))), handlers: (role) => ({ ...v6ChatHandlers(role), getThread: () => parseThread(THREAD_PHOTOS), listOutboxApprovals: async () => parseOutboxPage(outboxPage([])) }) as never });
// ---- the Chats composer when the 24 hour window is closed (owner, 19 Nov 2026) --------------------------------------------------------------------------
// flag off (CHAT_QUEUE_SCREENS unset): the old behaviour, the template picker, unchanged
const THREAD_CLOSED = () => parseThread({ ...THREAD, window_open: false });
const V6_TPLS = [
  { id: "77777777-aaaa-4aaa-8aaa-000000000001", name: "shop_update", language: "en", purpose: "followup", preview: "Hello Ravi, we tried to call you. Reply when you can.", variables: [] },
  { id: "77777777-aaaa-4aaa-8aaa-000000000002", name: "lead_ack", language: "en", purpose: "lead_ack", preview: "Hello Ravi, thank you for contacting Demo Silks.", variables: [] },
];
add({ id: "v6-chat-24h", roles: ["owner", "sales"], render: () => withEnv(V6, async () => (await import("@/app/app/tenants/[tenantId]/chats/[leadId]/page")).default(props({ leadId: LEAD_ID }, {}))), handlers: (role) => ({ ...v6ChatHandlers(role), getThread: THREAD_CLOSED, listChatTemplates: () => V6_TPLS }) as never });
// flag on: the box is always there; the queued message is read (QUEUED_FIXTURES are answers in the real wire shape)
const V6_QUEUE = { ...V6, CHAT_QUEUE_SCREENS: "1" };
const v6Queue = (role: Role, queued: keyof typeof QUEUED_FIXTURES | null) => ({ ...v6ChatHandlers(role), listOutboxApprovals: async () => parseOutboxPage(outboxPage([])), getThread: THREAD_CLOSED, readQueuedAndHello: () => ({ queued: queued === null ? null : parseQueuedMessage(QUEUED_FIXTURES[queued]), hello: { next: { text: "Hi, you contacted our shop about sarees. Reply here if you would like to continue.", needsApproval: false }, whyNot: null, last: null } }) });
const queueScenario = (id: string, queued: keyof typeof QUEUED_FIXTURES | null, roles: readonly Role[] = ["owner"]) =>
  add({ id, roles, render: () => withEnv(V6_QUEUE, async () => (await import("@/app/app/tenants/[tenantId]/chats/[leadId]/page")).default(props({ leadId: LEAD_ID }, {}))), handlers: (role) => v6Queue(role, queued) as never });
queueScenario("v6-chat-queue", null, ["owner", "sales", "viewer"]);
queueScenario("v6-chat-queue-waiting", "waiting");
queueScenario("v6-chat-queue-sending", "sending");
queueScenario("v6-chat-queue-sent", "sent"); // a message that went is not shown again after a reload: the box
queueScenario("v6-chat-queue-failed", "failed");
queueScenario("v6-chat-queue-expired", "expired");
queueScenario("v6-chat-queue-stopped", "stopped");
queueScenario("v6-chat-queue-night", "legacy_morning"); // the old night word reads as Sending…

// JOBS (the simplicity pass, Settings group A): Business, Team, Notifications and Language and theme as plain sentences with the choice inside, a "What it will do:" line and More choices. Same data as the cards of before; only drawn while JOBS is on.
const SETA_ENV = { DESIGN_V6: "1", JOBS: "mock", APP_V4: "1" };
const SETA_BUSINESS = (languages: string[] = ["en", "te"]) => () => parseWorkspaceProfile({ name: "Pavers Corner (synthetic)", type: "hardware_store", type_name: "Hardware store", type_label: null, city: "Guntur", phone: "+00 000 000 0001", address_line: "12-4-56, Gandhi Road", area: "Brodipet", pincode: "522002", languages, logo_url: null, name_used_in: ["menu_header", "assistant_greeting", "voice_preview", "call_opening", "whatsapp_opening"], updated_at: null });
const SETA_TEAM = (role: Role) => () => ({ ...TEAM, members: TEAM.members.map((m) => ({ ...m, is_you: m.user_id === "11111111-1111-4111-8111-111111111111" ? role === "owner" : false })) });
add({ id: "jobs-settings-a-landing", roles: ["owner", "admin", "sales"], render: () => withEnv(SETA_ENV, async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, {}))), handlers: (role) => ({ ...base(role), getWorkspaceProfile: SETA_BUSINESS(), getTeam: SETA_TEAM(role), getBusinessProfile: () => ({ gstin: "27AAPFU0939F1ZV", state: "Maharashtra" }) }) });
add({ id: "jobs-settings-a-business", roles: ["owner", "admin"], render: () => withEnv(SETA_ENV, async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "business" }))), handlers: (role) => ({ ...base(role), listPacks: async () => (await import("@/lib/packs/pack-test-kit")).packsWire().packs.map(parsePackSummary), getWorkspaceProfile: SETA_BUSINESS(), getBusinessProfile: () => ({ gstin: "27AAPFU0939F1ZV", state: "Maharashtra" }) }) });
add({ id: "jobs-settings-a-language", roles: ["owner", "sales"], render: () => withEnv(SETA_ENV, async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "language" }))), handlers: (role) => ({ ...base(role), getWorkspaceProfile: SETA_BUSINESS(["te", "en"]) }) });
add({ id: "jobs-settings-a-notifications", roles: ["owner"], render: () => withEnv(SETA_ENV, async () => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, { section: "notifications" }))), handlers: (role) => base(role) });
add({ id: "jobs-settings-a-team", roles: ROLES, render: () => withEnv({ JOBS: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/team/page")).default(props({}))), handlers: (role) => ({ ...base(role), getTeam: SETA_TEAM(role), listInvitations: () => INVITATIONS }) });
// ---- JOBS (C2, 19 Nov): the Settings cards of group B in plain sentences with the choice inside (Your assistant, Quotes, Connections, Privacy and data, Developer keys), with their effect lines and "More choices". Made-up data, nothing is sent. ----
const SETB_ENV = { JOBS: "mock" };
const SETB_HOME_ENV = { ...SETB_ENV, DESIGN_V6: "1", DEVELOPER_KEYS_SCREENS: "mock", PHONE_NUMBER_SCREENS: "mock" };
const settingsPage = async (query: Record<string, string>) => (await import("@/app/app/tenants/[tenantId]/settings/all/page")).default(props({}, query));
add({ id: "settings-quotes-jobs", roles: ["owner", "admin"], render: () => withEnv(SETB_ENV, () => settingsPage({ section: "quotes" })), handlers: (role) => ({ ...base(role), fetchQuotePolicyVersions: () => QUOTE_POLICIES }) });
add({ id: "settings-privacy-jobs", roles: ["owner", "admin", "sales"], render: () => withEnv(SETB_ENV, () => settingsPage({ section: "privacy" })), handlers: (role) => ({ ...base(role), ...PRIVACY_HANDLERS }) });
// (the assistant form is drawn itself: the page reaches it through a lazy chunk, and the other pages' snapshots rely on that chunk not being there)
add({
  id: "settings-assistant-jobs",
  roles: ["owner"],
  render: async () => {
    const { AssistantSettings } = await import("@/components/v2/app/assistant/AssistantSettings");
    const { assistantProfile } = await import("@/lib/assistant/defaults");
    const { CALL_LANG_NAMES } = await import("@/lib/assistant/types");
    const { wordsFor } = await import("@/i18n/app-words");
    const profile = assistantProfile(null);
    return <AssistantSettings simple words={wordsFor("en", ["asst.", "jobs.set.b."], ["bv.speaking.in"])} initial={{ ...profile.defaults, name: "Priya", lang: "en" }} profile={profile} shop="Demo Silks (synthetic)" langs={CALL_LANG_NAMES} canEdit testMode={false} saved actions={{ save: async () => ({ ok: true as const }) }} />;
  },
  handlers: (role) => base(role),
});
add({
  id: "settings-home-jobs",
  roles: ["owner", "sales"],
  render: () => withEnv(SETB_HOME_ENV, () => settingsPage({})),
  handlers: (role) => ({ ...waHandlers(role), getTeam: () => ({ ...TEAM, members: TEAM.members.map((m) => ({ ...m, is_you: m.user_id === "11111111-1111-4111-8111-111111111111" ? role === "owner" : false })) }), getVisitSettings: () => SETTINGS }),
});
// JOBS (the simplicity pass on the pages, owner 19 Nov): the filters of Calls and Leads, the period of Reports, "Get a number in [city]" and the Catalogue (the filters and the add/change form) as plain sentences with the choice inside, the rare things under "More choices"
const JP_ENV = { JOBS: "mock" };
const jpCalls = (search: Record<string, string> = {}) => () => withEnv({ ...V6, ...JP_ENV }, async () => (await import("@/app/app/tenants/[tenantId]/calls/page")).default(props({}, search)));
add({ id: "jobs-pg-calls", roles: ["owner", "sales"], render: jpCalls(), handlers: (role) => v6Calls(role) as never });
add({ id: "jobs-pg-calls-filtered", roles: ["owner"], render: jpCalls({ status: "no_answer", when: "7d", q: "sita" }), handlers: (role) => v6Calls(role) as never });
add({ id: "jobs-pg-calls-empty", roles: ["owner"], render: jpCalls(), handlers: (role) => v6Calls(role, {}, []) as never });
add({ id: "jobs-pg-leads", env: { ...LEADS_V6_ENV, ...JP_ENV }, roles: ["owner", "sales", "viewer"], render: leadsV6Page({}), handlers: leadsV6Reads });
add({ id: "jobs-pg-leads-filtered", env: { ...LEADS_V6_ENV, ...JP_ENV }, roles: ["owner"], render: leadsV6Page({ chip: "new", source: "meta_lead_ads" }), handlers: leadsV6Reads });
add({ id: "jobs-pg-leads-empty", env: { ...LEADS_V6_ENV, ...JP_ENV }, roles: ["owner"], render: leadsV6Page({}), handlers: (role) => ({ ...outreachReads(role), ...finderHandlers(null, [])(role), listDeskLeads: () => ({ leads: [], nextCursor: null }), listVisits: () => ({ from: "2026-08-22", to: "2026-10-22", items: [] }) }) });
const jpCatalogue = (search: Record<string, string> = {}) => () => withEnv({ ...V6_ENV, ...JP_ENV }, async () => (await cataloguePage())(props({}, search)));
add({ id: "jobs-pg-catalogue", roles: ["owner", "sales"], render: jpCatalogue(), handlers: catalogueHandlers });
add({ id: "jobs-pg-catalogue-filtered", roles: ["owner"], render: jpCatalogue({ fabric: "soft_silk", stock: "few_left", colour: "blue", q: "blue" }), handlers: catalogueHandlers });
add({ id: "jobs-pg-catalogue-new", roles: ["owner", "admin"], render: () => withEnv({ ...V6_ENV, ...JP_ENV }, async () => (await import("@/app/app/tenants/[tenantId]/catalogue/new/page")).default(props({}, {}))), handlers: base });
add({ id: "jobs-pg-catalogue-edit", roles: ["owner", "admin"], render: () => withEnv({ ...V6_ENV, ...JP_ENV }, async () => (await import("@/app/app/tenants/[tenantId]/catalogue/[itemId]/edit/page")).default(props({ itemId: ITEM_A }, {}))), handlers: catalogueHandlers });
// JOBS (owner 19 Nov, mock r3-04): What you sell in test mode (JOBS=mock: made-up examples). The style follows the business type's pack (a saree shop: Products; a clinic: Services; coaching: Courses; real estate: Properties; wholesale: Price lists);
// the Owner and an Admin fill and change it, Sales reads. The Owner's price rule (the exact price is the Owner's) is in the sheet's unit tests.
const sellPage = () => withEnv({ JOBS: "mock" }, async () => await (await import("@/app/app/tenants/[tenantId]/what-you-sell/page")).default(props({})));
const sellPack = (pack: string) => (role: Role): Record<string, Handler> => ({ ...base(role), getWorkspacePack: packOf(pack) });
add({ id: "what-you-sell-mock", roles: ["owner", "admin", "sales"], render: sellPage, handlers: sellPack("textiles") });
add({ id: "what-you-sell-mock-services", roles: ["owner"], render: sellPage, handlers: sellPack("clinic") });
add({ id: "what-you-sell-mock-courses", roles: ["owner"], render: sellPage, handlers: sellPack("coaching") });
add({ id: "what-you-sell-mock-properties", roles: ["owner"], render: sellPage, handlers: sellPack("real_estate") });
// WHAT_YOU_SELL_LISTS (29 Nov 2026): the owner's own lists, a list as a table, the columns, Add a list
const LIST_ID = "33333333-3333-4333-8333-333333333333";
const WYS_LIST = { id: LIST_ID, name: "Dress materials", kind: "products", is_main: false, row_count: 3, columns: [
  { key: "lining", label: "Lining", type: "choice", choices: ["Cotton", "Satin"], role: null, billing_period: null, quote_default: false },
  { key: "retail", label: "Retail price", type: "rupees", choices: [], role: "price", billing_period: "one_time", quote_default: true },
  { key: "stock", label: "Availability", type: "choice", choices: ["In stock", "Few left", "Out of stock"], role: "availability", billing_period: null, quote_default: false },
] };
const WYS_ROWS = { items: [{ id: "r1", name: "Cotton dress material, blue", cells: { lining: "Cotton", retail: 145000, stock: "In stock" }, active: true }, { id: "r2", name: "Chanderi dress material, mustard", cells: { lining: "Satin", retail: null, stock: "Few left" }, active: true }], next_cursor: null };
const listsEnv = <T,>(run: () => Promise<T>) => withEnv({ JOBS: "mock", WHAT_YOU_SELL_LISTS: "1" }, run);
const listsHandlers = (role: Role): Record<string, Handler> => ({ ...base(role), getWorkspacePack: packOf("textiles"), getLists: () => parseLists({ lists: [WYS_LIST, { ...WYS_LIST, id: "44444444-4444-4444-8444-444444444444", name: "Ebooks and guides", kind: "digital", row_count: 18 }] }), getList: () => parseList(WYS_LIST), getRows: () => parseRows(WYS_ROWS) });
add({ id: "what-you-sell-lists-home", roles: ["owner", "admin"], render: () => listsEnv(async () => (await import("@/app/app/tenants/[tenantId]/what-you-sell/page")).default(props({}))), handlers: listsHandlers });
add({ id: "what-you-sell-list", roles: ["owner", "admin", "sales"], render: () => listsEnv(async () => (await import("@/app/app/tenants/[tenantId]/what-you-sell/lists/[listId]/page")).default(props({ listId: LIST_ID }))), handlers: listsHandlers });
add({ id: "what-you-sell-list-columns", roles: ["owner", "admin"], render: () => listsEnv(async () => (await import("@/app/app/tenants/[tenantId]/what-you-sell/lists/[listId]/columns/page")).default(props({ listId: LIST_ID }))), handlers: listsHandlers });
add({ id: "what-you-sell-list-new", roles: ["owner", "admin"], render: () => listsEnv(async () => (await import("@/app/app/tenants/[tenantId]/what-you-sell/lists/new/page")).default(props({}))), handlers: listsHandlers });
// EMPLOYEES (26 Nov 2026): the AI Team as employees, the New AI employee wizard and one employee's page (C1's docs/contracts/employees.md)
const EMP_ID = "55555555-5555-4555-8555-555555555555";
const EMP_BASE = { role_title: null, status: "on", is_default: false, responsibilities: ["enquiry_reply"], extra_instructions: null, languages: ["te", "en"], auto_switch_language: true, allow_english_mixing: true, style: "friendly", speed: null, opening_line: {}, autonomy: { may_answer_prices: true, may_book_visits: true, may_send_media: false, may_talk_dues: false, max_discount_percent: 0, handover_owner_asked: true, handover_upset: true, handover_order_above_paise: null }, ask_first: ["send_message", "make_call", "give_discount", "promise_date"], hours: null, never_say: [], phone_number_id: null, persona_in: "employee", voices: { te: "te-ramya" }, calls_today: 0 };
const EMP_LIST = [{ ...EMP_BASE, id: "66666666-6666-4666-8666-666666666666", name: "Priya", role_code: "receptionist", role_title: "Receptionist", is_default: true, persona_in: "my_assistant", calls_today: 4 }, { ...EMP_BASE, id: EMP_ID, name: "Ravi", role_code: "follow_up", responsibilities: ["follow_up", "quote_chase"], calls_today: 0 }];
const empEnv = <T,>(run: () => Promise<T>) => withEnv({ JOBS: "mock", EMPLOYEES: "1" }, run);
const empHandlers = (limit: number) => (role: Role): Record<string, Handler> => ({ ...base(role), getEmployees: () => parseEmployees({ employees: EMP_LIST, limit }), getEmployee: () => parseEmployee(EMP_LIST[1]), getEmployeeActivity: () => parseEmployeeActivity({ calls: [{ id: "c1", direction: "outbound", state: "ended", purpose: "follow_up", language: "te", outcome: "interested", duration_s: 74, created_at: "2026-11-25T10:00:00Z" }] }) });
// the AI Team is ONE page (owner, 23 Dec 2026): the assistant on top of the jobs at /jobs; the old employees address opens it
add({ id: "employees-old-address", roles: ["owner"], render: () => empEnv(async () => { await (await import("@/app/app/tenants/[tenantId]/employees/page")).default(props({})); return <></>; }), handlers: empHandlers(1) });
add({ id: "employees-list", roles: ["owner", "admin", "sales"], render: () => empEnv(async () => (await import("@/app/app/tenants/[tenantId]/jobs/page")).default(props({}))), handlers: empHandlers(5) });
add({ id: "employees-list-full", roles: ["owner"], render: () => empEnv(async () => (await import("@/app/app/tenants/[tenantId]/jobs/page")).default(props({}))), handlers: empHandlers(2) });
add({ id: "employees-new", roles: ["owner", "admin"], render: () => empEnv(async () => (await import("@/app/app/tenants/[tenantId]/employees/new/page")).default(props({}))), handlers: empHandlers(5) });
add({ id: "employees-page", roles: ["owner", "sales"], render: () => empEnv(async () => (await import("@/app/app/tenants/[tenantId]/employees/[employeeId]/page")).default(props({ employeeId: EMP_ID }, { tab: "rules" }))), handlers: empHandlers(5) });
// what each employee's calls came to (GET /employees/results); every other scenario has an API without it (null, scenarios' base)
const EMP_NUMBERS = (n: number, asked: number | null) => ({ calls_answered: n, visits_booked: Math.floor(n / 4), call_backs: Math.floor(n / 3), not_answered: asked, average_seconds: n === 0 ? null : 80 });
const EMP_RESULTS = (role: Role) => parseEmployeeResults({ employees: EMP_LIST.map((e, i) => ({ employee_id: e.id, is_default: e.is_default, today: EMP_NUMBERS(3 * i, role === "sales" ? null : i), days_7: EMP_NUMBERS(12 + i, role === "sales" ? null : 2), days_30: EMP_NUMBERS(40 + i, role === "sales" ? null : 5) })) });
add({ id: "employees-results", until: "Visits booked", roles: ["owner", "sales"], render: () => copyEnv(async () => (await import("@/app/app/tenants/[tenantId]/employees/[employeeId]/page")).default(props({ employeeId: EMP_ID }, {}))), handlers: (role) => ({ ...copyHandlers(true)(role), readEmployeeResults: () => EMP_RESULTS(role) }) });
add({ id: "employees-results-list", until: "Last 7 days", roles: ["owner"], render: () => copyEnv(async () => (await import("@/app/app/tenants/[tenantId]/jobs/page")).default(props({}))), handlers: (role) => ({ ...copyHandlers(true)(role), readEmployeeResults: () => EMP_RESULTS(role) }) });
// EMPLOYEE_COPY (25 Dec 2026): the one short form, who answers which number; an API without it (404) keeps the wizard
const COPY_START = { main: { id: "66666666-6666-4666-8666-666666666666", name: "Priya", gender: "female" }, language: "te", business_type: "textiles", gender: "male", names: { male: ["Arjun", "Kiran", "Suresh"], female: ["Anjali", "Lakshmi", "Meera"] }, voices: [{ id: "te-arun", name: "Arun", gender: "male", language: "te", suggested: true }, { id: "te-ramya", name: "Ramya", gender: "female", language: "te", suggested: true }], rules: ["prices", "discounts", "refunds"] };
const COPY_LINES = { lines: [{ id: "77777777-7777-4777-8777-777777777771", number: "+919000000001", employee_id: null, answering: false }, { id: "77777777-7777-4777-8777-777777777772", number: "+919000000002", employee_id: EMP_ID, answering: true }], calls_at_once: 1 };
const copyEnv = <T,>(run: () => Promise<T>) => withEnv({ JOBS: "mock", EMPLOYEES: "1", EMPLOYEE_COPY: "1" }, run);
const copyHandlers = (has: boolean) => (role: Role): Record<string, Handler> => ({ ...empHandlers(2)(role), getCopyStart: () => (has ? parseCopyStart(COPY_START) : null), readAnsweredLines: () => (has ? parseLines(COPY_LINES) : null) });
add({ id: "employees-copy-new", until: "It already knows your business.", roles: ["owner", "admin"], render: () => copyEnv(async () => (await import("@/app/app/tenants/[tenantId]/employees/new/page")).default(props({}))), handlers: copyHandlers(true) });
add({ id: "employees-copy-new-old-api", until: "Step 1 of 7", roles: ["owner"], render: () => copyEnv(async () => (await import("@/app/app/tenants/[tenantId]/employees/new/page")).default(props({}))), handlers: (role) => ({ ...copyHandlers(false)(role), ...{ getEmployees: empHandlers(5)(role).getEmployees } }) });
add({ id: "employees-copy-phone", until: "Who answers which number", roles: ["owner", "sales"], render: () => copyEnv(async () => (await import("@/app/app/tenants/[tenantId]/employees/[employeeId]/page")).default(props({ employeeId: EMP_ID }, { tab: "phone" }))), handlers: copyHandlers(true) });
add({ id: "employees-copy-own", until: "should Arjun do?", roles: ["owner", "sales"], render: () => copyEnv(async () => (await import("@/app/app/tenants/[tenantId]/employees/[employeeId]/page")).default(props({ employeeId: EMP_ID }, { tab: "own" }))), handlers: (role) => ({ ...copyHandlers(true)(role), getEmployee: () => parseEmployee({ ...(EMP_LIST[1] as object), name: "Arjun", copy_of_main: true, voice_gender: "male", copy_rules: ["discounts"], extra_instructions: "Ask how many sarees a shop needs." }) }) });
// "Tell <name> what to change" (25 Dec 2026): what the copy has now; the box itself comes with the assistant's code (TellBox.test.tsx)
const OWN_NOW = { id: EMP_ID, name: "Arjun", main: false, language: "te", by_chat: true, items: [{ part: "name", value: "Arjun", shown: "Arjun" }, { part: "voice", value: "te-arun", shown: "Arun" }, { part: "greeting", value: null, shown: "Namaste, this is Arjun from Sri Lakshmi Silks.", from: "shops" }, { part: "tone", value: "calm_caring", shown: "calm_caring" }, { part: "job", value: null, shown: null }, { part: "never_say", value: ["discount"], shown: ["discount"] }] };
add({ id: "employees-copy-now", until: "As it is now", roles: ["owner"], render: () => copyEnv(async () => (await import("@/app/app/tenants/[tenantId]/employees/[employeeId]/page")).default(props({ employeeId: EMP_ID }, { tab: "own" }))), handlers: (role) => ({ ...copyHandlers(true)(role), getOwnNow: () => parseOwnNow(OWN_NOW), getEmployee: () => parseEmployee({ ...(EMP_LIST[1] as object), name: "Arjun", copy_of_main: true, voice_gender: "male", copy_rules: ["discounts"], extra_instructions: "Ask how many sarees a shop needs." }) }) });
add({ id: "employees-copy-numbers", until: "Ravi answers now", roles: ["owner", "admin"], render: () => copyEnv(async () => (await import("@/app/app/tenants/[tenantId]/phone-number/page")).default(props({}))), handlers: (role) => ({ ...copyHandlers(true)(role), ...ownNumbers([{ number: "+919000000001", display: "+91 90000 00001", type: "mobile", state: "calls_on", label: null }]) }) });
add({ id: "developers", roles: ["owner", "admin"], render: () => withEnv({ DEVELOPER_KEYS_SCREENS: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/developers/page")).default(props({}, { tab: "keys" }))), handlers: base });
// Instant leads, Activity and Queue (C1's instant-leads.md): the made-up rows of mock mode, so the words of both pages are on record
for (const [id, view] of [["instant-leads", "activity"], ["instant-leads-queue", "queue"]] as const)
  add({
    id,
    roles: ["owner", "sales"],
    env: { INSTANT_LEADS_SCREENS: "mock" },
    render: async () => (view === "activity" ? (await import("@/app/app/tenants/[tenantId]/instant-leads/page")).default(props({})) : (await import("@/app/app/tenants/[tenantId]/instant-leads/queue/page")).default(props({}))),
    handlers: base,
  });
// Send what the customer asks for (C1's send-on-request.md): the made-up rows of mock mode, so the page's words are on record
add({ id: "send-on-request", roles: ["owner", "admin", "sales"], env: { SEND_ON_REQUEST_SCREENS: "mock" }, render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/whatsapp/send-on-request/page")).default(props({})), handlers: base });
// The one easy setup flow (C1's setup-flow.md): the made-up plan of mock mode, so the page's words are on record (Owner and Admin only)
add({ id: "setup-flow", roles: ["owner", "admin"], env: { SETUP_FLOW_SCREENS: "mock" }, render: async () => (await import("@/app/app/tenants/[tenantId]/my-assistant/setup-flow/page")).default(props({})), handlers: base });
// WhatsApp provider connectors, Interakt and AiSensy (C1's wa-provider-connectors.md): the made-up providers of mock mode, so the page's words are on record (Owner and Admin only)
add({ id: "wa-providers", roles: ["owner", "admin"], env: { WA_PROVIDER_SCREENS: "mock" }, render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/whatsapp/providers/page")).default(props({})), handlers: base });
// Google Calendar two-way sync (C1's google-calendar.md): the made-up connected calendar of mock mode, so the page's words are on record
add({ id: "google-calendar", roles: ["owner", "admin", "sales"], env: { GOOGLE_CALENDAR_SCREENS: "mock" }, render: async () => (await import("@/app/app/tenants/[tenantId]/integrations/google-calendar/page")).default(props({})), handlers: base });
add({ id: "connectors", roles: ["owner", "admin"], render: () => withEnv({ CRM_PUSH_SCREENS: "mock" }, async () => (await import("@/app/app/tenants/[tenantId]/connectors/page")).default(props({}))), handlers: base });
add({ id: "developers-overview", roles: ["owner"], render: async () => (await import("@/app/app/tenants/[tenantId]/developers/page")).default(props({})), handlers: base });
add({ id: "what-you-sell-mock-pricelist", roles: ["owner", "sales"], render: sellPage, handlers: sellPack("wholesale_b2b") });

// CREDITS_SCREENS (29 Nov 2026): Credits and billing (balance, Add credits, low-balance line, statement, invoices) and one GST invoice
const creditsEnv = <T,>(run: () => Promise<T>) => withEnv({ ...V6_ENV, CREDITS_SCREENS: "1" }, run);
const CR_PRESETS = [500, 1000, 2000, 5000].map((r) => ({ added_paise: r * 100, gst_paise: r * 18, total_paise: r * 118, added_text: `₹${r.toLocaleString("en-IN")}`, gst_text: "", total_text: "" }));
const CR_EMP = { name: "Priya", role: "receptionist", is_default: true, status: "on", spent_paise: 5500, spent_text: "₹55", calls: 12, minutes: 11, avg_paise_per_call: 458, avg_per_call_text: "₹4.58", avg_call_seconds: 55, share: 0.7857 };
const CR_USAGE = {
  days: 30, total_spent_paise: 7000, total_spent_text: "₹70",
  employees: [{ ...CR_EMP, employee_id: "66666666-6666-4666-8666-666666666666" }, { ...CR_EMP, employee_id: "55555555-5555-4555-8555-555555555555", name: "Ravi", role: "follow_up", is_default: false, spent_paise: 1000, spent_text: "₹10", calls: 3, minutes: 2, avg_paise_per_call: 333, avg_per_call_text: "₹3.33", share: 0.1429 }],
  searches: { spent_paise: 500, spent_text: "₹5", searches: 10, share: 0.0714 }, balance_paise: 482500, balance_text: "₹4,825", daily_spend_paise: 233, runway_days: 2070, runway_text: "about 2070 days", spent_24h_paise: 900, spent_24h_text: "₹9", calls_30d: 15,
  last_top_up: { at: "2026-11-24T10:01:00Z", amount_paise: 100000, amount_text: "₹1,000" },
};
const crHandlers = (low: boolean, empty = false) => (role: Role): Record<string, Handler> => ({
  ...base(role),
  getBalance: () => parseBalanceAndDebt({ balance_paise: low ? 25000 : 482500, balance_text: low ? "₹250" : "₹4,825", low, minutes_estimate: low ? 3 : 96 }),
  getOptions: () => parseOptions({ gst_percent: 18, presets: CR_PRESETS, custom_min_rupees: 100, custom_max_rupees: 100000, mode: "fake", checkout_ready: true }),
  listTopups: () => parseTopups({ items: empty ? [] : [{ order_id: "order_1", state: "paid", added_text: "₹1,000", total_text: "₹1,180", created_at: "2026-11-24T10:00:00Z", paid_at: "2026-11-24T10:01:00Z", invoice_number: "S19-2627-000001", refunded: false }, { order_id: "order_2", state: "abandoned", added_text: "₹500", total_text: "₹590", created_at: "2026-11-23T10:00:00Z", paid_at: null, invoice_number: null, refunded: false }] }),
  getStatement: () => parseStatement({ items: empty ? [] : [{ at: "2026-11-24T10:01:00Z", kind: "credit", label: "Top-up", amount_paise: 100000, amount_text: "₹1,000", balance_after_text: "₹1,250", invoice_number: "S19-2627-000001" }, { at: "2026-11-24T12:00:00Z", kind: "usage", label: "Calls", amount_paise: -2500, amount_text: "-₹25", balance_after_text: "₹1,225", invoice_number: null }], has_more: false, balance_text: "₹1,225" }),
  getUsageByEmployee: () => parseUsageByEmployee(CR_USAGE),
  getWorkspaceProfile: () => parseWorkspaceProfile({ name: "Sri Lakshmi Textiles (synthetic)", type: "textiles", type_name: "Textiles", type_label: null, city: "Guntur", phone: null, address_line: "12 Main Road", area: "Brodipet", pincode: "522002", languages: ["te", "en"], logo_url: null, name_used_in: ["menu_header"], updated_at: null }),
  getBusinessProfile: () => ({ gstin: "36ABCDE1234F1Z5", state: "Telangana" }),
  getInvoice: () => parseInvoice({ number: "S19-2627-000001", kind: "topup", issued_at: "2026-11-24T10:01:00Z", description: "Stack19 credits", subtotal_text: "₹1,000", gst_text: "₹180", total_text: "₹1,180", gst_percent: 18, tax_split: "cgst_sgst", cgst_text: "₹90", sgst_text: "₹90", buyer_name: "Sri Lakshmi Textiles", buyer_gstin: "36ABCDE1234F1Z5", seller_name: "Stack19", seller_gstin: "36AAAAA0000A1Z5", seller_details_missing: false }),
});
add({ id: "credits-page", roles: ["owner", "admin"], render: () => creditsEnv(async () => (await import("@/app/app/tenants/[tenantId]/billing/page")).default(props({}))), handlers: crHandlers(false) });
add({ id: "credits-page-low", roles: ["owner"], render: () => creditsEnv(async () => (await import("@/app/app/tenants/[tenantId]/billing/page")).default(props({}))), handlers: crHandlers(true) });
add({ id: "credits-page-empty", roles: ["owner"], render: () => creditsEnv(async () => (await import("@/app/app/tenants/[tenantId]/billing/page")).default(props({}))), handlers: crHandlers(false, true) });
add({ id: "credits-page-debt", roles: ["owner"], render: () => creditsEnv(async () => (await import("@/app/app/tenants/[tenantId]/billing/page")).default(props({}))), handlers: (role) => ({ ...crHandlers(true)(role), getBalance: () => parseBalanceAndDebt({ balance_paise: 0, owed_paise: 3500, low: true }) }) });
const crPage = (search: Record<string, string>) => () => creditsEnv(async () => (await import("@/app/app/tenants/[tenantId]/billing/page")).default(props({}, search)));
add({ id: "credits-statement-tab", roles: ["owner", "admin"], render: crPage({ tab: "statement" }), handlers: crHandlers(false) });
add({ id: "credits-details-tab", roles: ["owner", "admin"], render: crPage({ tab: "details" }), handlers: crHandlers(false) });
// the next payment for the phone number as a bar, what was used as a bar (23 Dec 2026): a balance that does not cover it, one that does, and the limit for help in the app from 80%
const CR_NEXT = { balance_paise: 8850, low: false, minutes_estimate: 17, next_rent_paise: 49900, next_rent_due_on: "2027-01-18", rent_shortfall_paise: 41050, rent_overdue: false };
const CR_RENT = { ...CR_USAGE, total_spent_paise: 56400, total_spent_text: "₹564", searches: { spent_paise: 0, spent_text: "₹0", searches: 0, share: 0 }, rent: { label: "Phone number and other charges", spent_paise: 49900, spent_text: "₹499", share: 0.8848 } };
add({ id: "credits-next-short", roles: ["owner"], env: { USAGE_SCREENS: "1" }, render: crPage({}), handlers: (role) => ({ ...crHandlers(false)(role), getBalance: () => parseBalanceAndDebt(CR_NEXT), getUsageByEmployee: () => parseUsageByEmployee(CR_RENT), getAiUsage: () => parseAiUsage({ today_percent: 86, month_percent: 40, resets_at_today: "2026-12-23T18:30:00Z", resets_at_month: "2027-01-01T18:30:00Z", state: "warn" }) }) });
add({ id: "credits-next-covered", roles: ["owner"], render: crPage({}), handlers: (role) => ({ ...crHandlers(false)(role), getBalance: () => parseBalanceAndDebt({ ...CR_NEXT, balance_paise: 90000, rent_shortfall_paise: 0 }), getUsageByEmployee: () => parseUsageByEmployee(CR_RENT) }) });
// a shop whose calls are free (review of #1726): the usage API knows nothing about its calls (they are not charged), so no count and no "no calls" on Billing or on the old Usage page, only the limit for help in the app once it is near
const FREE_API = { balance_paise: 0, balance_text: "₹0", low: true, topup_available: true, plan_id: "calls_payg", plan_name: "Pay per use", exempt: true };
const freeShop = (api: object) => (role: Role): Record<string, Handler> => ({ ...crHandlers(false, true)(role), readBalance: () => parseMenuBalance(api), getUsageByEmployee: () => { throw new Error("a free shop's calls are not in this read"); }, getAiUsage: () => parseAiUsage({ today_percent: 86, month_percent: 40, resets_at_today: "2026-12-23T18:30:00Z", resets_at_month: "2027-01-01T18:30:00Z", state: "warn" }) });
add({ id: "billing-free-shop", roles: ["owner", "admin"], env: { USAGE_SCREENS: "1" }, render: crPage({}), handlers: freeShop(FREE_API) });
add({ id: "billing-early-access-plan", roles: ["owner"], env: { USAGE_SCREENS: "1" }, render: crPage({}), handlers: freeShop({ ...FREE_API, exempt: undefined, plan_id: "early_access" }) });
add({ id: "usage-early-access", roles: ["owner"], env: { USAGE_SCREENS: "1", CREDITS_SCREENS: "1", DESIGN_V6: "1", EARLY_ACCESS: "1" }, render: async () => (await import("@/app/app/tenants/[tenantId]/usage/page")).default(props({})), handlers: freeShop(FREE_API) });
// the same shop with an API that counted its real calls (`calls_from: "calls"`): they are shown
const FREE_USED = { ...CR_USAGE, calls_from: "calls" };
add({ id: "billing-free-shop-calls", roles: ["owner"], env: { USAGE_SCREENS: "1" }, render: crPage({}), handlers: (role) => ({ ...freeShop(FREE_API)(role), getUsageByEmployee: () => parseUsageByEmployee(FREE_USED) }) });
// ... and when none of its calls was answered: no "no calls" (missed calls are not in this count)
add({ id: "usage-early-access-none-answered", roles: ["owner"], env: { USAGE_SCREENS: "1", CREDITS_SCREENS: "1", DESIGN_V6: "1", EARLY_ACCESS: "1" }, render: async () => (await import("@/app/app/tenants/[tenantId]/usage/page")).default(props({})), handlers: (role) => ({ ...freeShop(FREE_API)(role), getUsageByEmployee: () => parseUsageByEmployee({ ...FREE_USED, employees: [], calls_30d: 0 }) }) });
add({ id: "usage-early-access-calls", roles: ["owner"], env: { USAGE_SCREENS: "1", CREDITS_SCREENS: "1", DESIGN_V6: "1", EARLY_ACCESS: "1" }, render: async () => (await import("@/app/app/tenants/[tenantId]/usage/page")).default(props({})), handlers: (role) => ({ ...freeShop(FREE_API)(role), getUsageByEmployee: () => parseUsageByEmployee(FREE_USED) }) });
// every payment of the next 31 days (`payments_due`): a number and an extra line in the same week and the next date after it; and a read that failed
const CR_WEEK = { ...CR_NEXT, next_rent_due_on: "2026-12-24", payments_due: { complete: true, items: [{ kind: "number", due_on: "2026-12-24", amount_paise: 49900, overdue: false }, { kind: "channel", due_on: "2026-12-26", amount_paise: 19900, overdue: false }, { kind: "number", due_on: "2027-01-10", amount_paise: 49900, overdue: false }], soon: { due_on: "2026-12-24", last_due_on: "2026-12-26", amount_paise: 69800, shortfall_paise: 60950, overdue: false, kinds: ["number", "channel"] }, later: { due_on: "2027-01-10", last_due_on: "2027-01-10", amount_paise: 49900, shortfall_paise: 110850, overdue: false, kinds: ["number"] } } };
add({ id: "credits-payments-week", roles: ["owner"], render: crPage({}), handlers: (role) => ({ ...crHandlers(false)(role), getBalance: () => parseBalanceAndDebt(CR_WEEK), getUsageByEmployee: () => parseUsageByEmployee(CR_RENT) }) });
add({ id: "credits-payments-unread", roles: ["owner"], render: crPage({}), handlers: (role) => ({ ...crHandlers(false)(role), getBalance: () => parseBalanceAndDebt({ ...CR_WEEK, balance_paise: 90000, rent_shortfall_paise: 0, payments_due: { complete: false, items: [], soon: null, later: null } }), getUsageByEmployee: () => parseUsageByEmployee(CR_RENT) }) });
add({ id: "credits-spend-90", roles: ["owner"], render: crPage({ days: "90" }), handlers: (role) => ({ ...crHandlers(false)(role), getUsageByEmployee: () => parseUsageByEmployee({ ...CR_USAGE, days: 90 }) }) });
add({ id: "credits-spend-nothing", roles: ["owner"], render: crPage({}), handlers: (role) => ({ ...crHandlers(false)(role), getUsageByEmployee: () => parseUsageByEmployee({ ...CR_USAGE, total_spent_paise: 0, total_spent_text: "₹0", employees: [{ ...CR_EMP, employee_id: "66666666-6666-4666-8666-666666666666", spent_paise: 0, spent_text: "₹0", calls: 0, minutes: 0, avg_paise_per_call: null, avg_per_call_text: null, avg_call_seconds: null, share: null }], searches: { spent_paise: 0, spent_text: "₹0", searches: 0, share: null }, daily_spend_paise: null, runway_days: null, runway_text: null, spent_24h_paise: 0, spent_24h_text: "₹0", calls_30d: 0, last_top_up: null }) }) });
add({ id: "credits-no-usage-route", roles: ["owner"], render: crPage({}), handlers: (role) => ({ ...crHandlers(false)(role), getUsageByEmployee: () => { throw new ApiRequestError(404, "not_found", "x"); } }) });
// PERFORMANCE (IA step 2; C1's docs/contracts/insights.md): how the calls went, a plain page for Owner, Admin and Sales
const PERF = { days: 30, include_test: false, attempt_limit: 3, calls: { total: 42, answered: 25, qualified: 12, callbacks: 4, answer_rate: 0.6098, qualified_rate: 0.48 }, never_reached: 5, speed_to_first_call_median_s: 190, avg_attempts_to_reach: 1.6, funnel: { received: 30, dialed: 26, answered: 20, qualified: 11, visit_booked: 6 }, by_day: Array.from({ length: 30 }, (_, i) => ({ day: `2026-11-${String(i + 1).padStart(2, "0")}`, calls: (i * 7) % 6, answered: (i * 7) % 4, qualified: (i * 7) % 2 })) };
const PERF_NONE = { ...PERF, calls: { total: 0, answered: 0, qualified: 0, callbacks: 0, answer_rate: null, qualified_rate: null }, never_reached: 0, speed_to_first_call_median_s: null, avg_attempts_to_reach: null, funnel: { received: 0, dialed: 0, answered: 0, qualified: 0, visit_booked: 0 }, by_day: PERF.by_day.map((d) => ({ ...d, calls: 0, answered: 0, qualified: 0 })) };
const perfPage = (search: Record<string, string> = {}) => () => withEnv({ ...V6_ENV, OUTREACH_SCREENS: "1" }, () => import("@/app/app/tenants/[tenantId]/performance/page").then((m) => m.default(props({}, search))));
const perfReads = (perf: unknown) => (role: Role): Record<string, Handler> => ({ ...reportsV6Reads(role), getPerformance: () => parsePerformance(perf) });
add({ id: "performance", roles: ["owner", "admin", "sales", "viewer"], render: perfPage(), handlers: perfReads(PERF) });
add({ id: "performance-empty", roles: ["owner"], render: perfPage(), handlers: (role) => ({ ...perfReads(PERF_NONE)(role), fetchQuotes: () => [], listLeadArrivals: () => ({ rows: [], nextCursor: null }), listVisits: () => ({ from: "2026-10-05", to: "2026-10-06", items: [] }) }) });
add({ id: "performance-90-with-test", roles: ["owner"], render: perfPage({ days: "90", test: "1" }), handlers: perfReads({ ...PERF, days: 90, include_test: true }) });
add({ id: "performance-not-available", roles: ["owner", "sales"], render: perfPage(), handlers: (role) => ({ ...reportsV6Reads(role), getPerformance: () => { throw new ApiRequestError(404, "not_found", "x"); } }) });
add({ id: "credits-invoice", roles: ["owner", "admin"], render: () => creditsEnv(async () => (await import("@/app/app/tenants/[tenantId]/billing/invoices/[number]/page")).default(props({ number: "S19-2627-000001" }))), handlers: crHandlers(false) });

// Developers > Webhooks and Activity (C1's webhooks-out.md and developer-api.md): one address that is failing and one that is fine, the five events, the counts and the requests; and the same tabs while the API has them off (404)
const HOOK_ID = "55555555-5555-4555-8555-555555555555";
const hookRaw = (id: string, url: string, over: Record<string, unknown> = {}) => ({ id, url, events: ["call.completed", "lead.created"], send_transcript: false, active: true, secret_last4: "k3Fq", secret_version: 1, created_at: "2026-11-24T10:00:00Z", created_by: "x", rotated_at: null, health: { status: "ok", failing_since: null, dead_letters_7d: 0, last_delivered_at: "2026-11-25T08:00:00Z" }, ...over });
const devTab = (tab: string) => () => withEnv({}, async () => (await import("@/app/app/tenants/[tenantId]/developers/page")).default(props({}, { tab })));
const devOpen = (role: Role): Record<string, Handler> => ({
  ...base(role),
  listEndpoints: () => parseEndpoints({ items: [hookRaw(HOOK_ID, "https://hooks.example.com/stack19", { health: { status: "failing", failing_since: "2026-11-25T06:00:00Z", dead_letters_7d: 2, last_delivered_at: null } }), hookRaw("66666666-6666-4666-8666-666666666666", "https://crm.example.com/in")] }),
  listEvents: () => parseEvents({ items: ["call.completed", "call.missed", "lead.created", "lead.updated", "job.outcome"].map((event) => ({ event, description: `When ${event.replace(".", " ")}` })) }),
  getActivityUsage: () => parseActivityUsage({ today: { requests: 12, leads: 3, calls_simulated: 1, campaigns: 0, errors: 2 }, month: { requests: 1500, leads: 40, calls_simulated: 9, campaigns: 1, errors: 7 }, limits: { requests_per_minute: 60, calls_per_minute: 10, campaigns_per_minute: 5, concurrent_calls: 10 } }),
  listActivity: () => parseActivity({ items: [{ id: "a1", key_name: "Website form", method: "POST", route: "/api/v1/leads", status: 201, latency_ms: 84, at: "2026-11-25T09:30:00Z" }, { id: "a2", key_name: "Website form", method: "POST", route: "/api/v1/leads", status: 422, latency_ms: 12, at: "2026-11-25T09:20:00Z" }], next_before: null }),
});
const devClosed = (role: Role): Record<string, Handler> => ({ ...base(role), listEndpoints: () => { throw new ApiRequestError(404, "not_found", "off"); }, listEvents: () => { throw new ApiRequestError(404, "not_found", "off"); }, getActivityUsage: () => { throw new ApiRequestError(404, "not_found", "off"); }, listActivity: () => { throw new ApiRequestError(404, "not_found", "off"); } });
add({ id: "developers-webhooks", roles: ["owner", "admin"], render: devTab("hooks"), handlers: devOpen });
add({ id: "developers-webhooks-closed", roles: ["owner"], render: devTab("hooks"), handlers: devClosed });
add({ id: "developers-activity", roles: ["owner", "admin"], render: devTab("activity"), handlers: devOpen });
add({ id: "developers-activity-closed", roles: ["owner"], render: devTab("activity"), handlers: devClosed });
// "Connect your tools" (CONNECT_V2_SCREENS): the start list at /lead-sources, and the Google Sheet step screen; both read the mock sources and the sample results connectors
add({ id: "connect-list", roles: ["owner", "admin"], env: { CONNECT_V2_SCREENS: "1", SOURCE_CARDS_SCREENS: "mock", CRM_PUSH_SCREENS: "mock", LEADS_SCREENS: "mock" }, render: async () => (await import("@/app/app/tenants/[tenantId]/lead-sources/page")).default(props({})), handlers: base });
add({ id: "connect-sheet", roles: ["owner", "admin"], until: "Share your sheet", env: { CONNECT_V2_SCREENS: "1", SOURCE_CARDS_SCREENS: "mock", LEADS_SCREENS: "mock" }, render: async () => (await import("@/app/app/tenants/[tenantId]/lead-sources/[tool]/page")).default(props({ tool: "sheet" })), handlers: base });
// The guided setup page (/setup; guided setup v1 and the "one go" start, 22 Dec 2026): Owner and Admin only. The wizard is a chunk of its own (GuidedSetup), so each waits for the first question (and the "one go" start, a chunk of its own too, where it is offered).
// What this device remembers of the questions (guided-store.ts, localStorage) is cleared before every scenario of the file (screens.test.tsx), so only "half done" carries a memory.
const setupPage = async () => (await import("@/app/app/tenants/[tenantId]/setup/page")).default(props({}, {}));
const FRESH_PROFILE = { name: "My business", type: "textile_shop", type_name: "Textile shop", type_label: null, city: null, phone: null, languages: [], logo_url: null, name_used_in: ["menu_header"], updated_at: null };
const setupReads = (role: Role, over: Record<string, Handler> = {}): Record<string, Handler> => ({
  ...base(role),
  getWorkspacePack: packOf(defaultPackId(), "legacy"),
  getWorkspaceProfile: () => parseWorkspaceProfile(FRESH_PROFILE),
  getVisitSettings: () => ({ ...SETTINGS, is_default: true }),
  listCatalogueItems: () => parseItemPage(pageJson([])),
  getOutboxSettings: () => ({ platform_switch_on: false, auto_send_enabled: false, per_customer_daily_limit: 3 }),
  fetchMembers: () => parseMembers(MEMBERS_JSON),
  // the assistant's list says the API has "talk once, confirm" (C1 #1709 knows `setup_draft`): the "one go" start is offered
  readKnows: () => ({ available: false, setupDraft: true }),
  ...over,
});
add({ id: "setup-first-visit", roles: ["owner"], until: "Tell me about your business in one go", render: setupPage, handlers: (role) => setupReads(role) });
add({
  id: "setup-half-done",
  roles: ["owner"],
  until: "When are you open?",
  render: async () => {
    // this device has answered the name and town and the street address, and stopped at the open days and hours
    (await import("@/components/v2/app/setup/guided-store")).writeGuided(TENANT, { at: "hours", saved: ["name", "address"] });
    return setupPage();
  },
  handlers: (role) => setupReads(role, {
    getWorkspaceProfile: () => parseWorkspaceProfile({ ...FRESH_PROFILE, name: "Demo Silks (synthetic)", city: "Guntur", languages: ["en", "te"], address_line: "12 Main Road (synthetic)", area: "Brodipet", pincode: "522002", updated_at: "2026-10-05T05:00:00+00:00" }),
  }),
});
// an older API without the draft route: the probe's GET answers 404, so the "one go" start is not offered and the step-by-step questions stand alone
add({ id: "setup-older-api", roles: ["owner"], until: "Language of the app", render: setupPage, handlers: (role) => setupReads(role, { readKnows: () => ({ available: false }) }) }); // (knows without setup_draft: an older API)
// the Admin: no address question (it is the Owner's)
add({ id: "setup-admin", roles: ["admin"], until: "Tell me about your business in one go", render: setupPage, handlers: (role) => setupReads(role) });
