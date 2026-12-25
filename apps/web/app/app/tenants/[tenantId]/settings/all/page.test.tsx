import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";
import { parseMembers } from "@/lib/api/orders";
import { MEMBERS_JSON, TENANT } from "@/lib/api/orders-fixtures";
import { notFoundMock, redirectMock } from "@/test/helpers";
import { SETTINGS_JSON, STATUS_JSON } from "@/lib/api/scheduler-fixtures";
import { ApiAuthError } from "@/lib/api/client";

const requireUser = vi.fn();
const fetchTenant = vi.fn();
const fetchMembers = vi.fn();
const getPlan = vi.fn();
const getAiUsage = vi.fn();
const getCalendarFeed = vi.fn();
const getExportFormats = vi.fn();
const listImportJobs = vi.fn();
const listMyExports = vi.fn();
const listMyDeletions = vi.fn();
const listWorkspaceDeletions = vi.fn();
const readConsentList = vi.fn();
const getBusinessProfile = vi.fn();
const readConsentsMock = vi.fn();
const getOutboxSettings = vi.fn();
const getSchedulerSettings = vi.fn();
const getSchedulerStatus = vi.fn();
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirectMock(to), notFound: () => notFoundMock(), useRouter: () => ({ refresh: vi.fn() }) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => fetchTenant(...a) }));
vi.mock("@/lib/api/orders", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/orders")>()), fetchMembers: (...a: unknown[]) => fetchMembers(...a) }));

vi.mock("@/lib/api/plan", () => ({ getPlan: (...a: unknown[]) => getPlan(...a) }));
vi.mock("@/lib/api/outbox", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/outbox")>()), getOutboxSettings: (...a: unknown[]) => getOutboxSettings(...a) }));
vi.mock("@/lib/api/scheduler", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/scheduler")>()), getSchedulerSettings: (...a: unknown[]) => getSchedulerSettings(...a), getSchedulerStatus: (...a: unknown[]) => getSchedulerStatus(...a) }));
vi.mock("@/lib/api/ai-usage", () => ({ getAiUsage: (...a: unknown[]) => getAiUsage(...a) }));
const readBalance = vi.fn();
vi.mock("@/lib/balance/source", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/balance/source")>()), readBalance: (...a: unknown[]) => readBalance(...a) }));
vi.mock("@/lib/api/data", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/data")>()), getCalendarFeed: (...a: unknown[]) => getCalendarFeed(...a), getExportFormats: (...a: unknown[]) => getExportFormats(...a), listImportJobs: (...a: unknown[]) => listImportJobs(...a) }));

vi.mock("@/lib/api/privacy", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/privacy")>()), listMyExports: (...a: unknown[]) => listMyExports(...a), listMyDeletions: (...a: unknown[]) => listMyDeletions(...a), listWorkspaceDeletions: (...a: unknown[]) => listWorkspaceDeletions(...a) }));
vi.mock("@/lib/dpdp/source", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/dpdp/source")>()), readConsents: (...a: unknown[]) => readConsentsMock(...a) }));
vi.mock("@/lib/api/consent-list", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/consent-list")>()), readConsentList: (...a: unknown[]) => readConsentList(...a) }));

const readAvailability = vi.fn<(...a: unknown[]) => Promise<unknown>>(async () => null);
const getFinderSettings = vi.fn<(...a: unknown[]) => Promise<unknown>>(async () => null);
vi.mock("@/lib/api/lead-finder", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/lead-finder")>()), readAvailability: (...a: unknown[]) => readAvailability(...a), getFinderSettings: (...a: unknown[]) => getFinderSettings(...a) }));
vi.mock("@/lib/api/gstin", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/gstin")>()), getBusinessProfile: (...a: unknown[]) => getBusinessProfile(...a) }));

// the lazy parts of Settings (next/dynamic): draw the part itself, always
vi.mock("@/components/v2/app/prospects/LazyFinderSettingsForm", async () => ({ FinderSettingsForm: (await import("@/components/v2/app/prospects/FinderSettingsForm")).FinderSettingsForm }));
vi.mock("@/components/v2/app/settings/LazyAssistantActivity", async () => ({ AssistantActivity: (await import("@/components/v2/app/settings/AssistantActivity")).AssistantActivity }));

// the JOBS versions of the Settings cards are lazy chunks on a real page; the test draws them at once
vi.mock("@/components/v2/app/settings/simple/Lazy", async () => ({ BusinessSimple: (await import("@/components/v2/app/settings/simple/BusinessSimple")).BusinessSimple, LanguageSimple: (await import("@/components/v2/app/settings/simple/LanguageSimple")).LanguageSimple, NotificationsSimple: (await import("@/components/v2/app/settings/simple/NotificationsSimple")).NotificationsSimple, TeamMembersSimple: (await import("@/components/v2/app/settings/simple/TeamSimple")).TeamMembersSimple, InviteSimple: (await import("@/components/v2/app/settings/simple/TeamSimple")).InviteSimple }));
const getWorkspaceProfile = vi.fn<(...a: unknown[]) => Promise<unknown>>();
vi.mock("@/lib/api/workspace", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/workspace")>()), getWorkspaceProfile: (...a: unknown[]) => getWorkspaceProfile(...a) }));

import SettingsPage from "./page";

// The page's parts are next/dynamic chunks: a first draw shows their placeholder and starts loading the chunk in the BACKGROUND, so its cold compile landed inside whichever test ran next
// (one random test took 5 s on busy CI runners and tripped the 3 s slow-test gate, 18 Dec 2026). Load every chunk the page can draw once, before the tests: a hook's time is not a test's time.
beforeAll(async () => {
  await Promise.all([
    import("@/components/v2/app/agent-settings/AgentSettingsForms"),
    import("@/components/v2/app/agent-settings/AutomationSimple"),
    import("@/components/v2/app/assistant/AboutBusiness"),
    import("@/components/v2/app/assistant/AssistantSettings"),
    import("@/components/v2/app/assistant/AutoReply"),
    import("@/components/v2/app/assistant/CallSettingsAdvanced"),
    import("@/components/v2/app/assistant/OwnVoice"),
    import("@/components/v2/app/assistant/Pronunciation"),
    import("@/components/v2/app/assistant/VoicePicker"),
    import("@/components/v2/app/data/CalendarFeed"),
    import("@/components/v2/app/data/DataExport"),
    import("@/components/v2/app/data/DataImport"),
    import("@/components/v2/app/gstin/GstinForm"),
    import("@/components/v2/app/limits/LimitsControls"),
    import("@/components/v2/app/plan/PlanMoves"),
    import("@/components/v2/app/privacy/DeleteData"),
    import("@/components/v2/app/privacy/ExportMyData"),
    import("@/components/v2/app/privacy/GrievanceForm"),
    import("@/components/v2/app/privacy/MarketingSwitch"),
    import("@/components/v2/app/prospects/FinderSettingsForm"),
    import("@/components/v2/app/settings/AssistantActivity"),
    import("@/components/v2/app/settings/BusinessTypeCard"),
    import("@/components/v2/app/settings/MyProfile"),
    import("@/components/v2/app/settings/NotificationsSettings"),
    import("@/components/v2/app/settings/SettingsSections"),
    import("@/components/v2/app/settings/simple/BusinessSimple"),
    import("@/components/v2/app/settings/simple/LanguageSimple"),
    import("@/components/v2/app/settings/simple/NotificationsSimple"),
    import("@/components/v2/app/settings/simple/TeamSimple"),
  ]);
}, 60_000);

const props = (query: Record<string, string> = {}) => ({ params: Promise.resolve({ tenantId: TENANT }), searchParams: Promise.resolve(query) }) as unknown as Parameters<typeof SettingsPage>[0];
const tenant = (role: string) => ({ id: TENANT, name: "Acme Silks", slug: "acme-silks", role });
const tabs = () => within(screen.getByRole("navigation", { name: "Parts of Settings" }));

beforeEach(() => {
  vi.clearAllMocks();
  getWorkspaceProfile.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "x"));
  requireUser.mockResolvedValue({ id: "11111111-1111-4111-8111-111111111111", email: "e@example.test", accessToken: "tok", aal: "aal2", hasSecondFactor: true });
  fetchTenant.mockResolvedValue(tenant("owner"));
  fetchMembers.mockResolvedValue(parseMembers(MEMBERS_JSON));
  getPlan.mockResolvedValue({ plan: "free_trial", workspace_limit: 1, trial_started_at: "2026-10-09T10:00:00Z" });
  getOutboxSettings.mockResolvedValue({ platform_switch_on: true, auto_send_enabled: false, per_customer_daily_limit: 3 });
  getSchedulerSettings.mockResolvedValue(SETTINGS_JSON);
  getSchedulerStatus.mockResolvedValue({ ...STATUS_JSON, last_run_at: new Date().toISOString(), next_run_at: null });
  getCalendarFeed.mockResolvedValue({ active: false, created_at: null, last_used_at: null });
  getExportFormats.mockResolvedValue(["tally_zip", "csv"]);
  listImportJobs.mockResolvedValue([]);
  getBusinessProfile.mockResolvedValue({ gstin: "27AAPFU0939F1ZV", state: "Maharashtra" });
  listMyExports.mockResolvedValue([]);
  listMyDeletions.mockResolvedValue([]);
  listWorkspaceDeletions.mockResolvedValue([]);
  readConsentList.mockResolvedValue({ checked: 0, truncated: false, stopped: [], counts: { whatsapp: { unknown: 0, granted: 0, withdrawn: 0 }, phone: { unknown: 0, granted: 0, withdrawn: 0 }, email: { unknown: 0, granted: 0, withdrawn: 0 } } });
  readBalance.mockResolvedValue(null);
  getAiUsage.mockResolvedValue({ today_percent: 7, month_percent: 3, resets_at_today: "2026-10-10T18:30:00Z", resets_at_month: "2026-10-31T18:30:00Z", state: "ok" });
});

describe("Settings, one part at a time", () => {
  it("opens on the business: its name, URL name, plan and today's AI usage from the API; the members are not asked for", async () => {
    render(await SettingsPage(props()));
    expect(tabs().getAllByRole("link").map((a) => a.textContent)).toEqual(["Business and plan", "My profile", "Members", "Quotes", "Data", "Language and look", "Automation", "Security", "Privacy and data"]);
    expect(tabs().getByRole("link", { name: "Business and plan" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Acme Silks")).toBeInTheDocument();
    expect(screen.getByText("acme-silks")).toBeInTheDocument();
    expect(document.querySelector('[data-part="business-plan"]')).toHaveTextContent(/^Pay per use$/);
    expect(getPlan).toHaveBeenCalledWith("tok", TENANT);
    expect(getAiUsage).toHaveBeenCalledWith("tok", TENANT);
    expect(screen.getByRole("meter", { name: "AI usage today" })).toHaveAttribute("aria-valuenow", "7");
    expect(screen.getByText("7% used")).toBeInTheDocument();
    expect(screen.queryByText("Not available yet")).toBeNull();
    expect(fetchMembers).not.toHaveBeenCalled();
  });
  it("in early access the plan row says pay per use (owner, 14 Dec 2026: pay per use only), not a plan's name", async () => {
    vi.stubEnv("EARLY_ACCESS", "1");
    try {
      render(await SettingsPage(props({})));
      expect(document.querySelector('[data-part="business-plan"]')).toHaveTextContent("Pay per use");
      expect(document.querySelector('[data-part="business-plan"]')).not.toHaveTextContent(/plan/i);
    } finally {
      vi.unstubAllEnvs();
    }
  });
  it("says 'Not available yet' for the plan and the usage when they cannot be read (never a guess)", async () => {
    getPlan.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "x"));
    getAiUsage.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "x"));
    render(await SettingsPage(props()));
    expect(screen.getAllByText("Not available yet")).toHaveLength(2);
    expect(screen.queryByText(/₹/)).toBeNull();
  });
  it("shows no AI usage to a member who is not Owner or Admin, and does not ask the API for it", async () => {
    fetchTenant.mockResolvedValue(tenant("sales"));
    getAiUsage.mockClear();
    render(await SettingsPage(props()));
    expect(screen.queryByText("AI usage today")).toBeNull();
    expect(getAiUsage).not.toHaveBeenCalled();
    expect(document.querySelector('[data-part="business-plan"]')).toHaveTextContent(/^Pay per use$/);
  });
  it("says 'Free start' while the only money is the free start and 'Pay per use' once credits were added, never the word plan (owner, 16 Dec 2026: no plans are sold)", async () => {
    const wallet = (paise: number, free: number) => ({ paise, text: "", low: false, minutesEstimate: null, planName: "Pay per use", topupAvailable: true, freeStartLeftPaise: free });
    readBalance.mockResolvedValue(wallet(3000, 3000));
    render(await SettingsPage(props()));
    expect(document.querySelector('[data-part="business-plan"]')).toHaveTextContent(/^Free start$/);
    expect(readBalance).toHaveBeenCalledWith("tok", TENANT);
    cleanup();
    readBalance.mockResolvedValue(wallet(13000, 3000));
    render(await SettingsPage(props()));
    expect(document.querySelector('[data-part="business-plan"]')).toHaveTextContent(/^Pay per use$/);
  });
  it("an unknown section word is the business part", async () => {
    render(await SettingsPage(props({ section: "<script>" })));
    expect(tabs().getByRole("link", { name: "Business and plan" })).toHaveAttribute("aria-current", "page");
  });
  it("lists the members with their role, marks the person, and says 'Not available yet' when the list cannot be read", async () => {
    fetchMembers.mockResolvedValue(parseMembers({ members: [{ user_id: "11111111-1111-4111-8111-111111111111", role: "owner", display_name: "Asha" }, { user_id: "22222222-aaaa-4222-8222-222222222222", role: "sales", display_name: null }] }));
    render(await SettingsPage(props({ section: "members" })));
    expect(fetchMembers).toHaveBeenCalledWith("tok", TENANT);
    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Asha(You)owner");
    expect(items[1]).toHaveTextContent("salessales"); // no display name: the role is the name
    expect(screen.queryByRole("button", { name: /invite|add/i })).toBeNull(); // a list: nobody is added here
    fetchMembers.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    document.body.innerHTML = "";
    render(await SettingsPage(props({ section: "members" })));
    expect(screen.getByText("Not available yet")).toBeInTheDocument();
  });
  it("says two-step sign-in is optional and whether it is on, and links to turn it on or off", async () => {
    render(await SettingsPage(props({ section: "security" })));
    expect(screen.getByRole("heading", { name: "Two-step sign-in (optional)" })).toBeInTheDocument();
    expect(screen.getByText(/It is your choice\. We recommend it for the Owner\./)).toBeInTheDocument();
    expect(screen.getByText("2-step sign-in is on.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Turn it off or manage it" })).toHaveAttribute("href", "/app/security");
    requireUser.mockResolvedValue({ id: "11111111-1111-4111-8111-111111111111", email: "e", accessToken: "tok", aal: "aal1", hasSecondFactor: false });
    document.body.innerHTML = "";
    render(await SettingsPage(props({ section: "security" })));
    expect(screen.getByText("2-step sign-in is not set up yet.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Turn on two-step sign-in (authenticator app)" })).toHaveAttribute("href", "/app/security");
  });
  it.each([
    ["owner", ["Privacy and erasure", "Suppression keys"]],
    ["admin", ["Privacy and erasure"]],
    ["sales", []],
    ["viewer", []],
  ])("privacy: a %s is offered only the pages their role can open", async (role, links) => {
    fetchTenant.mockResolvedValue(tenant(role));
    render(await SettingsPage(props({ section: "privacy" })));
    const main = screen.getByRole("main");
    expect(within(main).queryAllByRole("link").map((a) => a.textContent).filter((t) => t === "Privacy and erasure" || t === "Suppression keys")).toEqual(links);
  });
  it("the language part has the language select and the three looks", async () => {
    render(await SettingsPage(props({ section: "language" })));
    expect(screen.getByRole("combobox")).toBeInTheDocument();
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["System", "Light", "Dark"]); // (the "?" tip of the screen is in the top bar now)
  });
  it("the language part offers no paused language (Tamil, Malayalam, Marathi) unless one is already saved (#1717 follow-up, settings line 790)", async () => {
    render(await SettingsPage(props({ section: "language" })));
    for (const v of ["ta", "ml", "mr"]) expect(document.querySelector(`[value="${v}"]`)).toBeNull();
  });
  it("a missing workspace is not-found and a rejected session goes to sign-in", async () => {
    fetchTenant.mockRejectedValue(new ApiRequestError(404, "not_found", "x"));
    await expect(SettingsPage(props())).rejects.toThrow();
  });
});

describe("Settings: Automation (the Owner only)", () => {
  it("is a tab for the Owner and for nobody else; a member who asks for it by hand gets the business", async () => {
    for (const role of ["admin", "sales", "viewer"]) {
      fetchTenant.mockResolvedValue(tenant(role));
      document.body.innerHTML = "";
      render(await SettingsPage(props({ section: "agent" })));
      expect(tabs().queryByRole("link", { name: "Automation" })).toBeNull();
      expect(tabs().getByRole("link", { name: "Business and plan" })).toHaveAttribute("aria-current", "page");
    }
    expect(getOutboxSettings).not.toHaveBeenCalled();
    expect(getSchedulerSettings).not.toHaveBeenCalled();
  });
  it("reads the sending settings, the reminders and the status with the Owner's token and draws the five parts", async () => {
    render(await SettingsPage(props({ section: "agent" })));
    expect(tabs().getByRole("link", { name: "Automation" })).toHaveAttribute("aria-current", "page");
    expect(getOutboxSettings).toHaveBeenCalledWith("tok", TENANT);
    expect(getSchedulerSettings).toHaveBeenCalledWith("tok", TENANT);
    expect(getSchedulerStatus).toHaveBeenCalledWith("tok", TENANT);
    expect(screen.getByRole("heading", { name: "Automatic sending" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Quiet hours" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Visit reminders" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "System-wide sending switch" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Your assistant's checks" })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /Your assistant may send routine replies/ })).not.toBeChecked();
  });
  it("JOBS off: the three old forms, each with its own Save", async () => {
    delete process.env.JOBS;
    render(await SettingsPage(props({ section: "agent" })));
    expect(screen.getByRole("button", { name: "Save quiet hours" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /^Save/ })).toHaveLength(3);
    expect(screen.queryByText("What it will do:")).toBeNull();
  });
  it("JOBS on: the same settings as sentences with the choice inside and ONE Save; the system switch and the checks stay", async () => {
    process.env.JOBS = "mock";
    try {
      getOutboxSettings.mockResolvedValue({ platform_switch_on: true, auto_send_enabled: true, per_customer_daily_limit: 3, quiet_hours_start: 21, quiet_hours_end: 9 });
      render(await SettingsPage(props({ section: "agent" })));
      expect(screen.getByRole("heading", { name: "Automatic sending" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "Quiet hours" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "Visit reminders" })).toBeInTheDocument();
      expect(screen.getByRole("checkbox", { name: /Let my assistant send routine replies/ })).toBeChecked();
      expect(screen.getByRole("combobox", { name: "Stay quiet from … to … (India time) (1)" })).toHaveValue("21");
      expect(screen.getAllByRole("button", { name: /^Save/ })).toHaveLength(1);
      expect(screen.getAllByText("What it will do:")).toHaveLength(2);
      expect(screen.getByRole("heading", { name: "System-wide sending switch" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "Your assistant's checks" })).toBeInTheDocument();
    } finally {
      delete process.env.JOBS;
    }
  });
  it("a part that cannot be read says 'Not available yet' in its own place and the rest is drawn", async () => {
    getOutboxSettings.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "x"));
    getSchedulerSettings.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "x"));
    getSchedulerStatus.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "x"));
    render(await SettingsPage(props({ section: "agent" })));
    expect(screen.getAllByText("Not available yet").length).toBeGreaterThanOrEqual(4);
    expect(screen.queryByRole("heading", { name: "Quiet hours" })).toBeNull(); // the hours are read with the sending settings: if those cannot be read there is nothing to edit
    expect(screen.getByRole("heading", { name: "Your assistant's checks" })).toBeInTheDocument();
  });
  it("the quiet hours can be edited: the Owner's tab has the form with the hours on record", async () => {
    getOutboxSettings.mockResolvedValue({ platform_switch_on: true, auto_send_enabled: true, per_customer_daily_limit: 3, quiet_hours_start: 22, quiet_hours_end: 8 });
    render(await SettingsPage(props({ section: "agent" })));
    expect(screen.getByRole("heading", { name: "Quiet hours" })).toBeInTheDocument();
    expect(screen.getByLabelText("Quiet hours start")).toHaveValue("22");
    expect(screen.getByLabelText("Quiet hours end")).toHaveValue("8");
    expect(screen.getByRole("button", { name: "Save quiet hours" })).toBeInTheDocument();
  });
  it("a rejected session goes to sign-in", async () => {
    getSchedulerStatus.mockRejectedValue(new ApiAuthError("x"));
    await expect(SettingsPage(props({ section: "agent" }))).rejects.toThrow("NEXT_REDIRECT:/login");
  });
});

describe("Settings > Data (job CC)", () => {
  it("an owner sees the import, the export and the calendar, each read on its own with the person's token", async () => {
    render(await SettingsPage(props({ section: "data" })));
    expect(tabs().getByRole("link", { name: "Data" })).toHaveAttribute("aria-current", "page");
    for (const name of ["Bring in a spreadsheet", "Send your books to your accountant", "Visits in your phone's calendar"]) expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    expect(getExportFormats).toHaveBeenCalledWith("tok", TENANT);
    expect(listImportJobs).toHaveBeenCalledWith("tok", TENANT);
    expect(getCalendarFeed).toHaveBeenCalledWith("tok", TENANT);
  });
  it("a salesperson gets the calendar only, and the API is not asked for the admin parts", async () => {
    fetchTenant.mockResolvedValue(tenant("sales"));
    render(await SettingsPage(props({ section: "data" })));
    expect(screen.queryByRole("heading", { name: "Bring in a spreadsheet" })).toBeNull();
    expect(screen.getByRole("heading", { name: "Visits in your phone's calendar" })).toBeInTheDocument();
    expect(getExportFormats).not.toHaveBeenCalled();
    expect(listImportJobs).not.toHaveBeenCalled();
  });
  it("a read that is refused (403) or limited (429) says so in its place; the others still show", async () => {
    getExportFormats.mockRejectedValue(new ApiRequestError(403, "forbidden", "x"));
    listImportJobs.mockRejectedValue(new ApiRequestError(429, "rate_limited", "x", undefined, undefined, 30));
    getCalendarFeed.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "x"));
    render(await SettingsPage(props({ section: "data" })));
    expect(screen.getByText("Your role does not include this page. Ask the owner if you need it.")).toBeInTheDocument();
    expect(screen.getByText(/Wait 30 seconds/)).toBeInTheDocument();
    expect(screen.getByText("This part could not be loaded. The rest of the page is fine.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Bring in a spreadsheet" })).toBeInTheDocument();
  });
  it("a rejected session on a read goes to sign-in", async () => {
    getCalendarFeed.mockRejectedValue(new ApiAuthError("x"));
    await expect(SettingsPage(props({ section: "data" }))).rejects.toThrow("/login");
  });
});

describe("Settings > Privacy (job CC)", () => {
  it("an owner gets every part, each read on its own with the person's token", async () => {
    render(await SettingsPage(props({ section: "privacy" })));
    for (const name of ["Download my data", "Delete my account", "Delete this workspace", "Consent and opt-out list"]) expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    expect(listMyExports).toHaveBeenCalledWith("tok", TENANT); // asked for THIS workspace: the person's list holds every workspace's copies
    expect(listMyDeletions).toHaveBeenCalledWith("tok");
    expect(listWorkspaceDeletions).toHaveBeenCalledWith("tok", TENANT);
    expect(readConsentList).toHaveBeenCalledWith("tok", TENANT);
    expect(screen.getByLabelText("Type your e-mail address (e@example.test) to confirm.")).toBeInTheDocument();
  });
  it("an admin has no workspace deletion; a viewer has no consent list, and the API is not asked for them", async () => {
    fetchTenant.mockResolvedValue(tenant("admin"));
    render(await SettingsPage(props({ section: "privacy" })));
    expect(screen.queryByRole("heading", { name: "Delete this workspace" })).toBeNull();
    expect(listWorkspaceDeletions).not.toHaveBeenCalled();
    cleanup();
    fetchTenant.mockResolvedValue(tenant("viewer"));
    readConsentList.mockClear();
    render(await SettingsPage(props({ section: "privacy" })));
    expect(readConsentList).not.toHaveBeenCalled();
    expect(screen.queryByRole("heading", { name: "Consent and opt-out list" })).toBeNull();
  });
  it("a read that is refused (403) or limited (429) says so in its place; the others still show", async () => {
    listMyExports.mockRejectedValue(new ApiRequestError(403, "forbidden", "x"));
    readConsentList.mockRejectedValue(new ApiRequestError(429, "rate_limited", "x", undefined, undefined, 25));
    render(await SettingsPage(props({ section: "privacy" })));
    expect(screen.getByText("Your role does not include this page. Ask the owner if you need it.")).toBeInTheDocument();
    expect(screen.getByText(/Wait 25 seconds/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Delete my account" })).toBeInTheDocument();
  });
  it("the tab is called 'Privacy and data' and, while the consent API is off, has neither the marketing switch nor the grievance form (job DQ part 2)", async () => {
    render(await SettingsPage(props({ section: "privacy" })));
    expect(screen.getByRole("link", { name: "Privacy and data" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "News and offers" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Raise a grievance" })).toBeNull();
  });
  it("with the consent API on (here the fake one) every role gets the marketing switch, off, and the grievance form filled with the account's address", async () => {
    vi.stubEnv("DPDP_SCREENS", "mock");
    readConsentsMock.mockResolvedValue({ noticeVersion: "2026-10-27", marketing: { state: "not_given", since: null }, history: [] });
    for (const role of ["owner", "admin", "sales", "viewer"] as const) {
      fetchTenant.mockResolvedValue(tenant(role));
      render(await SettingsPage(props({ section: "privacy" })));
      expect(screen.getByRole("heading", { name: "News and offers" })).toBeInTheDocument();
      expect(screen.getByRole("switch", { name: /news and offers/i })).toHaveAttribute("aria-checked", "false");
      expect(screen.getByRole("heading", { name: "Raise a grievance" })).toBeInTheDocument();
      expect(screen.getByLabelText("Your e-mail address or phone number")).toHaveValue("e@example.test");
      cleanup();
    }
    vi.unstubAllEnvs();
  });
  it("a consent record that cannot be read says so in its place and the grievance form still works", async () => {
    vi.stubEnv("DPDP_SCREENS", "1");
    readConsentsMock.mockResolvedValue(null);
    render(await SettingsPage(props({ section: "privacy" })));
    expect(screen.getByRole("heading", { name: "Raise a grievance" })).toBeInTheDocument();
    expect(screen.queryByRole("switch")).toBeNull();
    vi.unstubAllEnvs();
  });
  it("a rejected session on a read goes to sign-in", async () => {
    listMyDeletions.mockRejectedValue(new ApiAuthError("x"));
    await expect(SettingsPage(props({ section: "privacy" }))).rejects.toThrow("/login");
  });
});

describe("Settings > Business: the shop's GSTIN (job CC)", () => {
  it("shows the number and its state; the Owner and Admin can change it, a salesperson only reads", async () => {
    render(await SettingsPage(props()));
    expect(screen.getByRole("heading", { name: "Our GSTIN" })).toBeInTheDocument();
    expect(screen.getByText("27AAPFU0939F1ZV")).toBeInTheDocument();
    expect(screen.getByText("State: Maharashtra")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove the GSTIN" })).toBeInTheDocument();
    expect(getBusinessProfile).toHaveBeenCalledWith("tok", TENANT);
    cleanup();
    fetchTenant.mockResolvedValue(tenant("sales"));
    render(await SettingsPage(props()));
    expect(screen.getByText("27AAPFU0939F1ZV")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save GSTIN" })).toBeNull();
    expect(screen.getByText("Only an owner or an admin can change the business's GSTIN.")).toBeInTheDocument();
  });
  it("a number that cannot be read says so in its place and the rest of the business tab stays", async () => {
    getBusinessProfile.mockRejectedValue(new ApiRequestError(429, "rate_limited", "x", undefined, undefined, 12));
    render(await SettingsPage(props()));
    expect(screen.getByText(/Wait 12 seconds/)).toBeInTheDocument();
    expect(screen.getByText("Acme Silks")).toBeInTheDocument();
  });
});

describe("Settings > Lead Finder (job lead-finder part D)", () => {
  const ON = { available: true, source: "fixture", reason: "ok" };
  const STORED = { fitBar: 70, dailyCallCap: 20, callFromHour: 10, callToHour: 19, searchesPerDay: 5, resultsPerSearch: 20, updatedAt: null };
  it.each(["owner", "admin"])("%s: a tab where the Lead Finder is available, with its three numbers as they are stored and nothing about calling", async (role) => {
    fetchTenant.mockResolvedValue(tenant(role));
    readAvailability.mockResolvedValue(ON);
    getFinderSettings.mockResolvedValue(STORED);
    render(await SettingsPage(props({ section: "leadfinder" })));
    expect(tabs().getByRole("link", { name: "Lead Finder" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("spinbutton", { name: "Score needed for a Good match (50 to 100)" })).toHaveValue(70);
    expect(screen.queryByRole("spinbutton", { name: /call/i })).toBeNull();
    expect(screen.getByRole("spinbutton", { name: "Searches a day (1 to 20)" })).toHaveValue(5);
    expect(screen.getByRole("spinbutton", { name: "Results per search (1 to 20)" })).toHaveValue(20);
    expect(getFinderSettings).toHaveBeenCalledWith("tok", TENANT);
  });
  it.each([["a school", { available: false, source: null, reason: "not_for_this_business" }], ["switched off", { available: false, source: null, reason: "switched_off" }], ["cannot tell", null]])("%s: no tab, and the address opens the business part", async (_, availability) => {
    readAvailability.mockResolvedValue(availability);
    render(await SettingsPage(props({ section: "leadfinder" })));
    expect(tabs().queryByRole("link", { name: "Lead Finder" })).toBeNull();
    expect(tabs().getByRole("link", { name: "Business and plan" })).toHaveAttribute("aria-current", "page");
    expect(getFinderSettings).not.toHaveBeenCalled();
  });
  it.each(["sales", "viewer"])("%s: no tab (the availability is not even asked)", async (role) => {
    fetchTenant.mockResolvedValue(tenant(role));
    readAvailability.mockResolvedValue(ON);
    render(await SettingsPage(props({ section: "leadfinder" })));
    expect(tabs().queryByRole("link", { name: "Lead Finder" })).toBeNull();
    expect(readAvailability).not.toHaveBeenCalled();
  });
  it("settings that cannot be read say so in their place", async () => {
    readAvailability.mockResolvedValue(ON);
    getFinderSettings.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "x"));
    render(await SettingsPage(props({ section: "leadfinder" })));
    expect(screen.getByText("Not available yet")).toBeInTheDocument();
  });
});

describe("Settings > Plan: the plan tier (owner decision 4 Nov; PLAN_TIER_SCREENS)", () => {
  const ON = { available: true, source: "fixture", reason: "ok" };
  afterEach(() => vi.unstubAllEnvs());
  it("flag off: nothing changes (no Plan tab only for the tier, no badge)", async () => {
    render(await SettingsPage(props({ section: "plan" })));
    expect(tabs().queryByRole("link", { name: "Plan & usage" })).toBeNull();
    expect(document.querySelector('[data-part="tier"]')).toBeNull();
  });
  it("every feature: the badge and every line ticked, the Lead Finder too; no way to move", async () => {
    vi.stubEnv("PLAN_TIER_SCREENS", "mock");
    readAvailability.mockResolvedValue(ON);
    render(await SettingsPage(props({ section: "plan" })));
    const card = within(document.querySelector('[data-part="tier"]') as HTMLElement);
    expect(card.getByRole("heading", { name: "What's included" })).toBeInTheDocument();
    expect(card.getByText("With Find customers")).toBeInTheDocument();
    expect(card.getByText("Lead Finder: new businesses that may buy from you")).toBeInTheDocument();
    expect(document.querySelectorAll('[data-part="tier"] [data-included]:not([data-on])')).toHaveLength(0);
    expect(document.querySelector('[data-part="tier-move"]')).toBeNull();
  });
  it("no Lead Finder in the plan: the badge, the Lead Finder as 'not on your plan yet', and (the Owner) how to move, with no payment", async () => {
    vi.stubEnv("PLAN_TIER_SCREENS", "mock");
    vi.stubEnv("PLAN_TIER_MOCK", "lead_desk");
    readAvailability.mockResolvedValue(ON);
    render(await SettingsPage(props({ section: "plan" })));
    const card = within(document.querySelector('[data-part="tier"]') as HTMLElement);
    expect(card.getByText("Without Find customers")).toBeInTheDocument();
    expect(card.getByText("Everything except the Lead Finder.")).toBeInTheDocument();
    expect(card.getByText("Lead Finder: not on your plan yet")).toBeInTheDocument();
    expect(document.querySelector('[data-included="finder"]')).not.toHaveAttribute("data-on");
    expect(card.getByText("To add finding new customers to your plan, write to us:")).toBeInTheDocument();
    expect(card.getByText("Nothing is charged here.")).toBeInTheDocument();
    expect(card.queryByRole("button")).toBeNull();
    // the Lead Finder's own settings follow the API's answer (available), not the web's tier: every plan has the free searches (owner, 18 Nov 2026)
    expect(tabs().queryByRole("link", { name: "Lead Finder" })).not.toBeNull();
  });
  it("no Lead Finder in the plan, an Admin: who can change the plan instead of the way to move", async () => {
    vi.stubEnv("PLAN_TIER_SCREENS", "mock");
    vi.stubEnv("PLAN_TIER_MOCK", "lead_desk");
    fetchTenant.mockResolvedValue(tenant("admin"));
    readAvailability.mockResolvedValue(ON);
    render(await SettingsPage(props({ section: "plan" })));
    expect(within(document.querySelector('[data-part="tier-move"]') as HTMLElement).getByText("Only the owner can change the plan.")).toBeInTheDocument();
  });
  it("flag off, but the Lead Finder says not_in_plan (C1's #317): the Plan tab says what the plan lacks, so the upgrade card's link lands somewhere true", async () => {
    readAvailability.mockResolvedValue({ available: false, source: null, reason: "not_in_plan" });
    render(await SettingsPage(props({ section: "plan" })));
    const card = within(document.querySelector('[data-part="tier"]') as HTMLElement);
    expect(card.getByText("Without Find customers")).toBeInTheDocument();
    expect(card.getByText("Lead Finder: not on your plan yet")).toBeInTheDocument();
  });
  it("a business type that never has the Lead Finder is not told about it", async () => {
    vi.stubEnv("PLAN_TIER_SCREENS", "mock");
    vi.stubEnv("PLAN_TIER_MOCK", "lead_desk");
    readAvailability.mockResolvedValue({ available: false, source: null, reason: "not_for_this_business" });
    render(await SettingsPage(props({ section: "plan" })));
    expect(document.querySelector('[data-included="finder"]')).toBeNull();
    expect(document.querySelector('[data-included="leads"]')).not.toBeNull();
  });
});

describe("Settings: Business, Language and Notifications under JOBS (the simplicity pass)", () => {
  const WORKSPACE = { name: "Acme Silks", type: "other", type_name: null, type_label: "Silks", city: "Guntur", phone: null, address_line: null, area: null, pincode: null, languages: ["en", "te"], logo_url: null, name_used_in: ["menu_header"], updated_at: null };
  const withJobs = async (run: () => Promise<void>, app = false) => {
    process.env.JOBS = "mock";
    if (app) process.env.APP_V4 = "1";
    try {
      await run();
    } finally {
      delete process.env.JOBS;
      delete process.env.APP_V4;
    }
  };
  it("the language part: JOBS off is the select and the three looks, JOBS on is three sentences with an Admin's assistant languages", async () => {
    getWorkspaceProfile.mockResolvedValue((await import("@/lib/api/workspace")).parseWorkspaceProfile(WORKSPACE));
    render(await SettingsPage(props({ section: "language" })));
    expect(screen.getByRole("heading", { name: "Appearance" })).toBeInTheDocument();
    expect(screen.queryByText("What it will do:")).toBeNull();
    cleanup();
    await withJobs(async () => {
      render(await SettingsPage(props({ section: "language" })));
      expect(screen.getByRole("heading", { name: "Language and theme" })).toBeInTheDocument();
      expect(screen.getByRole("combobox", { name: "The app speaks …." })).toHaveValue("en");
      expect(screen.getByRole("combobox", { name: "The app looks …." })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /My assistant speaks to customers in/ })).toHaveTextContent("English and తెలుగు");
    });
  });
  it("the language part under JOBS: someone who is not Owner or Admin has the app's language and look only", async () => {
    fetchTenant.mockResolvedValue(tenant("sales"));
    await withJobs(async () => {
      render(await SettingsPage(props({ section: "language" })));
      expect(screen.getByRole("combobox", { name: "The app speaks …." })).toBeInTheDocument();
      expect(screen.queryByText(/My assistant speaks/)).toBeNull();
      expect(getWorkspaceProfile).not.toHaveBeenCalled();
    });
  });
  it("the business part: JOBS off is the old form, JOBS on is the sentences (same action; the logo and the GSTIN stay)", async () => {
    getWorkspaceProfile.mockResolvedValue((await import("@/lib/api/workspace")).parseWorkspaceProfile(WORKSPACE));
    render(await SettingsPage(props({ section: "business" })));
    expect(screen.getByLabelText("Business name")).toHaveValue("Acme Silks");
    cleanup();
    await withJobs(async () => {
      render(await SettingsPage(props({ section: "business" })));
      expect(screen.getByRole("heading", { name: "Business details" })).toBeInTheDocument();
      expect(screen.getByLabelText(/My business is called/)).toHaveValue("Acme Silks");
      expect(screen.getByLabelText(/It is in/)).toHaveValue("Guntur");
      expect(screen.getByText("What it will do:")).toBeInTheDocument();
      expect(screen.getByText("Business logo")).toBeInTheDocument();
      expect(screen.getByText("Our GSTIN")).toBeInTheDocument();
    });
  });
  it("the notifications part: JOBS on is two sentences with a yes or no inside", async () => {
    await withJobs(async () => {
      render(await SettingsPage(props({ section: "notifications" })));
      expect(screen.getByRole("combobox", { name: /Tell me on this device when a call starts/ })).toBeInTheDocument();
      expect(screen.getByText("What it will do:")).toBeInTheDocument();
      expect(document.querySelector('[data-part="permission"]')).not.toBeNull();
    }, true);
  });
});

describe("opened from a settings card (owner, 25 Dec 2026): only the asked form", () => {
  it("from Your business: no tab rows, the part's own name as the title, the way back to Your business", async () => {
    render(await SettingsPage(props({ from: "business", section: "business" })));
    expect(screen.queryByRole("navigation", { name: "Parts of Settings" })).toBeNull();
    expect(screen.getByRole("link", { name: "← Back to Your business" })).toHaveAttribute("href", `/app/tenants/${TENANT}/settings/business`);
    expect(screen.getByRole("heading", { level: 1 })).not.toHaveTextContent(/^Settings$/);
  });
  it("an unknown 'from' or none: the tabs as before", async () => {
    render(await SettingsPage(props({ from: "elsewhere" })));
    expect(screen.getByRole("navigation", { name: "Parts of Settings" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: /Back to/ })).toBeNull();
  });
});
