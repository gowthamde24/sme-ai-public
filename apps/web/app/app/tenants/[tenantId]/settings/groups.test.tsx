import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({
  role: "owner",
  profile: vi.fn(),
  name: vi.fn(),
  picker: vi.fn(),
  auto: vi.fn(),
  limits: vi.fn(),
  balance: vi.fn(),
  members: vi.fn(),
  pack: vi.fn(),
  speaks: vi.fn(),
  autonomy: vi.fn(),
  phone: vi.fn(),
  outbox: vi.fn(),
  mfa: true,
}));
vi.mock("@/lib/billing-v6/source", () => ({ readBillingBalance: (...a: unknown[]) => h.balance(...a) }));
vi.mock("@/lib/limits/source", () => ({ readLimitsRaw: (...a: unknown[]) => h.limits(...a) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok", email: "ravi@example.test", hasSecondFactor: h.mfa }) }));
vi.mock("./settings-v6-data", () => ({ readBusinessNumber: (...a: unknown[]) => h.phone(...a) }));
vi.mock("@/lib/api/outbox", () => ({ getOutboxSettings: (...a: unknown[]) => h.outbox(...a) }));
vi.mock("@/lib/api/autonomy", () => ({ getAutonomy: (...a: unknown[]) => h.autonomy(...a) }));
vi.mock("../autonomy-actions", () => ({ saveAutonomyAction: vi.fn() }));
vi.mock("@/components/v2/app/assistant-autonomy/LazyAutonomyChoice", () => ({ AutonomyChoice: ({ initial, canEdit }: { initial: { level: string }; canEdit: boolean }) => <p data-part="autonomy-mock">{initial.level}:{String(canEdit)}</p> }));
vi.mock("@/lib/api/how-speaks", () => ({ getHowSpeaks: (...a: unknown[]) => h.speaks(...a) }));
vi.mock("@/lib/api/orders", () => ({ fetchMembers: (...a: unknown[]) => h.members(...a) }));
vi.mock("@/lib/packs/read", () => ({ readPackCached: (...a: unknown[]) => h.pack(...a) }));
vi.mock("@/lib/api/workspace", () => ({ getWorkspaceProfile: (...a: unknown[]) => h.profile(...a) }));
vi.mock("@/lib/assistant/source", () => ({ readAssistantName: (...a: unknown[]) => h.name(...a), readAssistantNameForEdit: async (...a: unknown[]) => ({ name: await h.name(...a) }) }));
vi.mock("@/lib/voice-picker/source", () => ({ readVoicePicker: (...a: unknown[]) => h.picker(...a) }));
vi.mock("@/lib/auto-reply/source", () => ({ readAutoReply: (...a: unknown[]) => h.auto(...a) }));
vi.mock("../assistant-actions", () => ({ renameAssistantAction: vi.fn() }));
vi.mock("@/components/v2/app/settings/LazyAssistantNameCard", () => ({ AssistantNameCard: ({ name }: { name: string | null }) => <p data-part="name-card">{name ?? "no name"}</p> }));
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
import MoneyGroup from "./money/page";
import SettingsHome from "./page";

const T = "22222222-2222-4222-8222-222222222222";
const B = `/app/tenants/${T}`;
const props = (query: Record<string, string | string[]> = {}) => ({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve(query) }) as never;
const anchors = (html: string) => [...html.matchAll(/<a ([^>]*)>/g)].map((m) => ({ row: /data-row="([a-z_]+)"/.exec(m[1])?.[1], href: /href="([^"]+)"/.exec(m[1])?.[1] })).filter((x) => x.row);
const hrefs = (html: string) => anchors(html).map((x) => x.row);
const rowHrefs = (html: string) => Object.fromEntries(anchors(html).map((x) => [x.row, x.href]));
const draw = async (page: (p: never) => Promise<React.ReactElement>, query?: Record<string, string | string[]>) => renderToStaticMarkup(await page(props(query)));
beforeEach(() => {
  h.profile.mockReset().mockResolvedValue({ languages: ["te", "en"] });
  h.name.mockReset().mockResolvedValue("Ravi");
  h.picker.mockReset().mockResolvedValue({ mode: "ok", data: { gender: "female", voices: [{ id: "te-ramya", language: "te", name: "Ramya", gender: "female" }], choices: { te: "te-ramya" }, active: { te: "te-ramya" } } });
  h.auto.mockReset().mockResolvedValue({ mode: "ok", data: { enabled: true } });
  h.limits.mockReset().mockResolvedValue({ messageHours: { start: 21, end: 9, canTighten: true }, callHours: { days: [1, 2, 3, 4, 5, 6], from: 600, to: 1140, source: "assistant", canTighten: true }, effective: { messages: { start: 21, end: 9 }, calls: { days: [1], from: 600, to: 1140, narrowedBy: "law" } }, kinds: [{ kind: "call_visits", mode: "needs_ok" }], caps: [{ key: "messages_per_customer_per_day", value: 10, unit: "messages", field: "message_daily_limit", canTighten: true }] });
  h.autonomy.mockReset().mockRejectedValue(new Error("route not there yet"));
  h.speaks.mockReset().mockResolvedValue({ tone: { value: "calm_caring", source: "saved" } });
  h.members.mockReset().mockResolvedValue([{}, {}, {}]);
  h.pack.mockReset().mockResolvedValue({ packId: "textiles", names: { en: "Saree shop", te: "చీరల షాప్" }, modules: ["visits"] });
  h.phone.mockReset().mockResolvedValue({ state: "on", number: "+91 40 1234 5678" });
  h.outbox.mockReset().mockResolvedValue({ platform_switch_on: true, auto_send_enabled: true, per_customer_daily_limit: 3, quiet_hours_start: 21, quiet_hours_end: 9 });
  h.mfa = true;
  h.profile.mockResolvedValue({ name: "Ravi Silks", city: "Hyderabad", languages: ["te", "en"] });
  h.balance.mockReset().mockResolvedValue({ text: "₹1,095", minutesEstimate: 219, planName: "Pro", low: false });
  h.role = "owner";
  vi.stubEnv("APP_V4", "1");
  vi.stubEnv("ASSISTANT_SCREENS", "1");
  vi.stubEnv("SPEAKS_PANEL_SCREENS", "1");
  vi.stubEnv("VOICE_PICKER_SCREENS", "1");
  vi.stubEnv("JOBS", "1");
  vi.stubEnv("EMPLOYEES", "1");
});

describe("Settings: five plain rows", () => {
  it("the Owner sees the five groups, each opening its own page; Money is Billing", async () => {
    const html = await draw(SettingsHome as never);
    expect(rowHrefs(html)).toEqual({ business: `${B}/settings/business`, assistant: `${B}/settings/assistant`, calls: `${B}/settings/calls`, money: `${B}/settings/money`, account: `${B}/settings/account` });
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
  it("Your business: the name and town, the kind of business, the team and my profile each SAY where they stand with one button; fields behind More for admins; a Sales person has only the team and their profile", async () => {
    let html = await draw(BusinessGroup as never);
    expect([...html.matchAll(/<li data-row="([a-z]+)"/g)].map((m) => m[1])).toEqual(["name", "type", "team", "me"]);
    expect(html).toContain("Ravi Silks, Hyderabad");
    expect(html).toContain("Saree shop");
    expect(html).toContain("3 people");
    expect(html).toContain("ravi@example.test");
    expect(html).toContain(`href="${B}/settings/all?from=business&amp;section=business"`); // (the name's Change: the name and town are there)
    expect(html).toContain(`href="${B}/settings/all?from=business&amp;section=members"`);
    expect(html).toContain(`href="${B}/settings/all?from=business&amp;section=profile"`);
    expect(rowHrefs(html)).toEqual({ hours: `${B}/visits?view=hours`, shop: `${B}/settings/all?from=business`, fields: `${B}/settings/all?from=business&amp;section=fields` }); // the hours are the Visits hours; the address, GST and logo are on the page with no section (app audit 22 Dec, item 1)
    expect(html).toContain("Opening hours");
    h.role = "sales";
    html = await draw(BusinessGroup as never);
    expect([...html.matchAll(/<li data-row="([a-z]+)"/g)].map((m) => m[1])).toEqual(["team", "me"]);
    expect(html).not.toContain("<details");
    expect(h.profile).toHaveBeenCalledTimes(1); // (only the first, the Owner's, page asked for the business profile)
  });
  it("a read that fails says so in its own row and keeps the button; one person is '1 person'", async () => {
    h.profile.mockRejectedValue(new Error("down"));
    h.pack.mockResolvedValue(null);
    h.members.mockResolvedValue([{}]);
    const html = await draw(BusinessGroup as never);
    expect(html.match(/Could not be read just now\./g)?.length).toBe(2);
    expect(html).toContain("1 person");
    expect(html.match(/>Change</g)?.length).toBe(3);
  });
  it("Your assistant: the name field, then rows that SAY where things stand (languages, voice, what it may do on its own) with one Change each; knowledge, practice, employees, quote rules and Everything it did behind More; not for Sales or Viewers", async () => {
    const html = await draw(AssistantGroup as never);
    expect(html).toContain('data-part="name-card"');
    expect(html).toContain("Ravi");
    expect(html).toContain("తెలుగు, English");
    expect(html).toContain("Ramya, a woman&#x27;s voice");
    expect(html).toContain("Answer routine questions. It answers routine WhatsApp messages by itself, and a simple price question with your saved prices; a last price, a discount, other money matters, a promise or a complaint wait for you.");
    expect(html).toContain("Recommended");
    expect(html).toContain("Calm and caring. Slow and gentle: reassuring for a worried caller.");
    expect([...html.matchAll(/<li data-row="([a-z]+)"/g)].map((m) => m[1])).toEqual(["langs", "voice", "tone", "auto"]);
    expect(html.match(/>Change</g)?.length).toBe(4);
    const r = rowHrefs(html);
    expect(Object.keys(r)).toEqual(["knowledge", "practice", "employees", "quotes", "followups", "activity"]);
    expect(r.followups).toBe(`${B}/followups/policy`); // the Owner's way to the follow-up policy, also while follow-ups are off and their tab is hidden
    expect(html).toContain("Follow-up policy");
    expect(html).toContain(`href="${B}/ai-team/training?section=voice"`);
    expect(html).toContain(`href="${B}/ai-team/training?section=rules"`);
    expect(html).toContain("More (6)");
    h.role = "admin";
    expect(Object.keys(rowHrefs(await draw(AssistantGroup as never)))).toEqual(["knowledge", "practice", "employees", "quotes", "activity"]); // only the Owner publishes a follow-up policy
    h.role = "viewer";
    await expect(draw(AssistantGroup as never)).rejects.toThrow("notFound");
  });
  it("no language saved is 'Not chosen yet'; only a failed read says it could not be read", async () => {
    const row = (html: string) => /<li data-row="langs"[\s\S]*?<\/li>/.exec(html)?.[0] ?? "";
    h.profile.mockResolvedValue({ languages: [] });
    expect(row(await draw(AssistantGroup as never))).toContain("Not chosen yet");
    h.profile.mockRejectedValue(new Error("down"));
    const failed = row(await draw(AssistantGroup as never));
    expect(failed).toContain("Could not be read just now.");
    expect(failed).not.toContain("Not chosen yet");
  });
  it("what it may do on its own is one of THREE plain choices read from today's two stored settings: replies on + visits wait = routine (Recommended); replies off + visits wait = ask; replies on + visits alone = book visits; replies off + visits alone = a mix, said as it is", async () => {
    const put = async (enabled: boolean, mode: string) => {
      h.auto.mockResolvedValue({ mode: "ok", data: { enabled } });
      h.limits.mockResolvedValue({ messageHours: null, callHours: null, effective: null, kinds: [{ kind: "call_visits", mode }], caps: [] });
      return draw(AssistantGroup as never);
    };
    let html = await put(false, "needs_ok");
    expect(html).toContain("Ask me about everything. Nothing goes out without your OK.");
    expect(html).not.toContain("Recommended");
    html = await put(true, "alone");
    expect(html).toContain("Answer, and book visits by itself. It also books visits, on calls and on WhatsApp; a last price, a discount, promises and complaints still wait for you.");
    expect(html).not.toContain("Recommended");
    html = await put(false, "alone");
    expect(html).toContain("A mix of your own. It asks you before replying on WhatsApp, but books visits on calls by itself.");
  });
  it("with automatic sending off (Automation), the page says WhatsApp messages wait, with Turn on for the Owner; nothing is said while it is on or the choice is 'ask me' (app audit 22 Dec, item 7)", async () => {
    expect(await draw(AssistantGroup as never)).not.toContain('data-part="auto-send-off"');
    h.outbox.mockResolvedValue({ platform_switch_on: true, auto_send_enabled: false, per_customer_daily_limit: 3, quiet_hours_start: 21, quiet_hours_end: 9 });
    let html = await draw(AssistantGroup as never);
    expect(html).toContain("Automatic WhatsApp sending is off, so its replies wait for your OK.");
    expect(html).toContain(`href="${B}/settings/all?from=assistant&amp;section=agent"`);
    h.role = "admin";
    html = await draw(AssistantGroup as never);
    expect(html).toContain('data-part="auto-send-off"');
    expect(html).not.toContain(`href="${B}/settings/all?from=assistant&amp;section=agent"`);
    h.role = "owner";
    h.auto.mockResolvedValue({ mode: "ok", data: { enabled: false } }); // replies off + visits wait = "ask me about everything"
    expect(await draw(AssistantGroup as never)).not.toContain('data-part="auto-send-off"');
  });
  it("with C1's autonomy route the three-choice radio replaces the read-only row (Owner can save, Admin only reads); without the route the read-only row stays", async () => {
    h.autonomy.mockResolvedValue({ level: "routine", autoReply: true, bookVisits: false, saved: true });
    let html = await draw(AssistantGroup as never);
    expect(html).toContain('data-part="autonomy-mock"');
    expect(html).toContain("routine:true");
    expect([...html.matchAll(/<li data-row="([a-z]+)"/g)].map((m) => m[1])).toEqual(["langs", "voice", "tone"]);
    h.role = "admin";
    html = await draw(AssistantGroup as never);
    expect(html).toContain("routine:false");
    h.autonomy.mockRejectedValue(new Error("404"));
    html = await draw(AssistantGroup as never);
    expect(html).not.toContain('data-part="autonomy-mock"');
    expect([...html.matchAll(/<li data-row="([a-z]+)"/g)].map((m) => m[1])).toEqual(["langs", "voice", "tone", "auto"]);
  });
  it("the tone is the ONE stored tone, read in plain words (warm is friendly); the usual for the business type says so; a failed read says so in its own row; no row while the panel is off", async () => {
    h.speaks.mockResolvedValue({ tone: { value: "warm", source: "pack_default" } });
    let html = await draw(AssistantGroup as never);
    expect(html).toContain("Friendly. Relaxed and warm, like talking to a regular customer. The usual for your kind of business; nobody has changed it.");
    expect(html).toContain(`href="${B}/ai-team/training?section=voice"`);
    h.speaks.mockRejectedValue(new Error("down"));
    h.profile.mockResolvedValue(null);
    h.picker.mockRejectedValue(new Error("down"));
    h.auto.mockResolvedValue({ mode: "unavailable" });
    html = await draw(AssistantGroup as never);
    expect(html.match(/Could not be read just now\./g)?.length).toBe(4);
    vi.stubEnv("SPEAKS_PANEL_SCREENS", "");
    html = await draw(AssistantGroup as never);
    expect([...html.matchAll(/<li data-row="([a-z]+)"/g)].map((m) => m[1])).toEqual(["langs", "voice", "auto"]);
  });
  it("Calls and messages: the phone number, ONE night line from the API's own hours, the most messages a customer gets in a day (Recommended at the usual 10), alerts; limits, call hours and do-not-call behind More", async () => {
    const html = await draw(CallsGroup as never);
    expect([...html.matchAll(/<li data-row="([a-z]+)"/g)].map((m) => m[1])).toEqual(["phone", "night", "perday", "alerts"]);
    expect(html).toContain("No messages between 9 pm and 9 am. No calls outside 10 am to 7 pm.");
    expect(html).toContain("At most 10 a day");
    expect(html).toContain("Recommended");
    expect(html).not.toContain("Changed from the usual");
    expect(html).toContain("+91 40 1234 5678"); // the number itself (app audit 22 Dec, item 37)
    expect(html).toContain("Only while the app is open");
    expect(html).toContain(`href="${B}/phone-number"`);
    expect(html).toContain(`href="${B}/settings/all?from=calls&amp;section=agent"`); // the Owner's one editor for the window and the daily number
    expect(Object.keys(rowHrefs(html))).toEqual(["limits", "calls_hours", "keep", "dnc"]);
    expect(html).toContain("More (4)");
  });
  it("a changed daily number says 'Changed from the usual'; an Admin's Change opens Limits (the Automation editor is the Owner's); a failed read says so and keeps the button", async () => {
    h.limits.mockResolvedValue({ messageHours: null, callHours: null, effective: null, caps: [{ key: "messages_per_customer_per_day", value: 3, unit: "messages", field: "message_daily_limit", canTighten: false }] });
    h.role = "admin";
    let html = await draw(CallsGroup as never);
    expect(html).toContain("At most 3 a day");
    expect(html).toContain("Changed from the usual");
    expect(html).not.toContain("Recommended");
    expect(html).toContain(`href="${B}/settings/all?from=calls&amp;section=limits"`);
    expect(html).not.toContain(`section=agent`);
    const cap = (value: number | null) => ({ messageHours: null, callHours: null, effective: null, caps: [{ key: "messages_per_customer_per_day", value, unit: "messages", field: "message_daily_limit", canTighten: true }] });
    h.limits.mockResolvedValue(cap(1500));
    expect(await draw(CallsGroup as never)).toContain("At most 1,500 a day");
    h.limits.mockResolvedValue(cap(null)); // the shop chose no limit: said, never "could not be read"
    html = await draw(CallsGroup as never);
    expect(html).toContain("No limit");
    expect(html).toContain("Changed from the usual");
    expect(html.match(/Could not be read just now\./g)?.length).toBe(1); // the night line only: this answer has no hours
    h.limits.mockRejectedValue(new Error("down"));
    html = await draw(CallsGroup as never);
    expect(html.match(/Could not be read just now\./g)?.length).toBe(2); // the night line and the daily number
    expect(html.match(/>Change</g)?.length).toBe(4);
    h.role = "sales";
    await expect(draw(CallsGroup as never)).rejects.toThrow("notFound");
  });
  it("the phone row says 'No number yet' when there is none, and 'Could not be read just now' when the read failed (app audit 22 Dec, item 37)", async () => {
    h.phone.mockResolvedValue({ state: "none", number: null });
    expect(await draw(CallsGroup as never)).toContain("No number yet");
    h.phone.mockResolvedValue(null);
    expect((await draw(CallsGroup as never)).match(/Could not be read just now\./g)?.length).toBe(1);
  });
  it("Your business: no Opening hours row for a business type without visits", async () => {
    h.pack.mockResolvedValue({ packId: "consultants_agencies", names: { en: "Agency" }, modules: [] });
    expect(Object.keys(rowHrefs(await draw(BusinessGroup as never)))).toEqual(["shop", "fields"]);
  });
  it("Money: the balance in rupees and minutes, the plan, the statement and the billing details, each opening the Billing page at its tab; invoices, Check my payments and the whole page behind More; 'Running low' says so", async () => {
    let html = await draw(MoneyGroup as never);
    expect([...html.matchAll(/<li data-row="([a-z]+)"/g)].map((m) => m[1])).toEqual(["balance", "plan", "statement", "details"]);
    expect(html).toContain("₹1,095 (about 219 minutes of calls)");
    expect(html).toContain(">Pro<");
    expect(html).toContain(`href="${B}/billing?tab=statement"`);
    expect(html).toContain(`href="${B}/billing?tab=details"`);
    expect(Object.keys(rowHrefs(html))).toEqual(["invoices", "checkpay", "billing"]);
    expect(html).not.toContain("Running low");
    h.balance.mockResolvedValue({ text: "₹40", minutesEstimate: null, planName: null, low: true });
    html = await draw(MoneyGroup as never);
    expect(html).toContain("Running low");
    expect(html).toContain("No plan yet");
    h.balance.mockRejectedValue(new Error("down"));
    expect((await draw(MoneyGroup as never)).match(/Could not be read just now\./g)?.length).toBe(2);
  });
  it("Money: a free shop (the API's exempt true) has no Add credits; any other answer keeps it (review of #1713)", async () => {
    h.balance.mockResolvedValue({ text: "₹0", minutesEstimate: 0, planName: "Pay per use", low: false, exempt: true });
    let html = await draw(MoneyGroup as never);
    expect(html).not.toContain("Add credits");
    expect(html).toContain('data-row="balance"');
    h.balance.mockResolvedValue({ text: "₹0", minutesEstimate: 0, planName: "Pay per use", low: false });
    html = await draw(MoneyGroup as never);
    expect(html).toContain("Add credits");
  });
  it("Money is for Owner and Admin only and is not there while the free early access is on (nothing to pay)", async () => {
    h.role = "viewer";
    await expect(draw(MoneyGroup as never)).rejects.toThrow("notFound");
    h.role = "owner";
    vi.stubEnv("EARLY_ACCESS", "1");
    await expect(draw(MoneyGroup as never)).rejects.toThrow("notFound");
    expect(Object.keys(rowHrefs(await draw(SettingsHome as never)))).not.toContain("money");
    vi.stubEnv("EARLY_ACCESS", "");
  });
  it("Account and safety: two-step sign-in (on or off, in words), what we keep, your data and the app's language; developers and connected apps behind More for admins only", async () => {
    let html = await draw(AccountGroup as never);
    expect([...html.matchAll(/<li data-row="([a-z]+)"/g)].map((m) => m[1])).toEqual(["security", "privacy", "data", "language"]);
    expect(html).toContain("On: you sign in with a code as well as your password.");
    expect(html).toContain(">Manage<");
    expect(html).toContain(`href="/app/security"`);
    expect(html).toContain("English");
    expect(Object.keys(rowHrefs(html))).toEqual(["developers", "integrations"]);
    h.mfa = false;
    h.role = "sales";
    html = await draw(AccountGroup as never);
    expect(html).toContain("Off: only your password protects your account.");
    expect(html).toContain(">Turn on<");
    expect(Object.keys(rowHrefs(html))).toEqual([]);
    expect(html).not.toContain("<details");
  });
  it("a row for a feature that is off is not drawn (no dead link)", async () => {
    vi.stubEnv("EMPLOYEES", "");
    vi.stubEnv("APP_V4", "");
    vi.stubEnv("JOBS", "");
    expect(Object.keys(rowHrefs(await draw(AssistantGroup as never)))).toEqual(["knowledge", "practice", "quotes", "followups"]);
    const html = await draw(CallsGroup as never);
    expect([...html.matchAll(/<li data-row="([a-z]+)"/g)].map((m) => m[1])).toEqual(["phone", "night", "perday"]); // no alerts row without APP_V4
    expect(Object.keys(rowHrefs(html))).toEqual(["calls_hours", "keep"]); // no limits (APP_V4), no do-not-call (JOBS)
  });
  it("no group page has more than four rows before More", async () => {
    for (const page of [BusinessGroup, AssistantGroup, CallsGroup, AccountGroup]) {
      const html = await draw(page as never);
      const first = html.split("<details")[0];
      expect(Object.keys(rowHrefs(first)).length).toBeLessThanOrEqual(4);
    }
  });
});
