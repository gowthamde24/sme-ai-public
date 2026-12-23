import { beforeEach, describe, expect, it, vi } from "vitest";

const getPlan = vi.fn();
const getAiUsage = vi.fn();
const readToday = vi.fn();
const getWorkspaceProfile = vi.fn();
vi.mock("@/lib/api/workspace", () => ({ getWorkspaceProfile: (...a: unknown[]) => getWorkspaceProfile(...a) }));
const LOGO = "https://s.example/logo.png?sig=1";
vi.mock("@/lib/api/plan", () => ({ getPlan: (...a: unknown[]) => getPlan(...a) }));
vi.mock("@/lib/api/ai-usage", () => ({ getAiUsage: (...a: unknown[]) => getAiUsage(...a) }));
const readPack = vi.fn();
vi.mock("@/lib/packs/read", () => ({ readPackCached: (...a: unknown[]) => readPack(...a) }));
vi.mock("./tenants/[tenantId]/today-read", () => ({ readTodayCached: (...a: unknown[]) => readToday(...a) }));
const readBalance = vi.fn(async (..._a: unknown[]): Promise<unknown> => null);
const readAssistantStatus = vi.fn(async (..._a: unknown[]): Promise<unknown> => null);
vi.mock("@/lib/balance/source", () => ({ readBalance: (...a: unknown[]) => readBalance(...a) }));
vi.mock("@/lib/assistant-status/source", () => ({ readAssistantStatus: (...a: unknown[]) => readAssistantStatus(...a) }));
const readAvailability = vi.fn();
vi.mock("@/lib/api/lead-finder", () => ({ readAvailability: (...a: unknown[]) => readAvailability(...a) }));

import { ApiAuthError, ApiContractError, ApiRequestError } from "@/lib/api/client";

import { defaultWorkspacePack, otherPackIds, packFiles, workspacePack } from "@/lib/packs/pack-test-kit";
import { packFrame } from "@/lib/packs/resolve";

import { readFrameData } from "./frame-data";

const FIXTURE = defaultWorkspacePack();
const PACK = packFrame(FIXTURE, "en");
/** The pack with the Lead Finder's tab: its word is "Find customers" whatever the pack calls it (owner, 18 Nov 2026). */
const TAB = { ...PACK, labels: { ...PACK.labels, "nav.item.retailers": "Find customers" } };

const PLAN = { plan: "free_trial", workspace_limit: 1, trial_started_at: "2026-10-09T10:00:00Z" };
const USAGE = { spent_paise: 15, cap_paise: 200, left_paise: 185 };
const TODAY = { cards: { waiting: 3, money_held_paise: 0, orders_open: 1 }, needs_you: [], recent: [] };
const T = "22222222-2222-2222-2222-222222222222";

describe("readFrameData", () => {
  beforeEach(() => {
    readPack.mockResolvedValue(FIXTURE);
    getWorkspaceProfile.mockResolvedValue({ logoUrl: LOGO });
    readAvailability.mockResolvedValue({ available: true, source: "fixture", reason: "ok" });
  });
  it("brings in the plan, the usage and the waiting count with the person's token", async () => {
    getPlan.mockResolvedValue(PLAN);
    getAiUsage.mockResolvedValue(USAGE);
    readToday.mockResolvedValue(TODAY);
    expect(await readFrameData("tok", T)).toEqual({ plan: PLAN, usage: USAGE, waiting: 3, ready: true, showUsage: true, live: false, logoUrl: LOGO, pack: TAB, v4: false });
    expect(getPlan).toHaveBeenCalledWith("tok", T);
    expect(getAiUsage).toHaveBeenCalledWith("tok", T);
    expect(readToday).toHaveBeenCalledWith("tok", T);
  });
  it("CONNECT_V2_SCREENS: the frame says so and carries the name of the first tab of the Connectors row ('Connect your tools', in the person's language); off: nothing", async () => {
    getPlan.mockResolvedValue(PLAN);
    getAiUsage.mockResolvedValue(USAGE);
    readToday.mockResolvedValue(TODAY);
    vi.stubEnv("CONNECT_V2_SCREENS", "1");
    try {
      const on = await readFrameData("tok", T);
      expect(on.connect).toBe("Connectors"); // the name of the tab, plain data in the person's language
      expect((await readFrameData("tok", T, "hi")).connect).not.toBe("Connectors");
    } finally {
      vi.unstubAllEnvs();
    }
    const off = await readFrameData("tok", T);
    expect(off.connect).toBeUndefined();
  });
  it("design system v6: the balance and the assistant's state are asked together with the six reads, not after the slowest of them", async () => {
    vi.stubEnv("DESIGN_V6", "1");
    try {
      let planAnswer: (v: unknown) => void = () => undefined;
      getPlan.mockReturnValue(new Promise((r) => (planAnswer = r)));
      getAiUsage.mockResolvedValue(USAGE);
      readToday.mockResolvedValue(TODAY);
      readBalance.mockResolvedValue({ text: "₹1,550", low: false, minutesEstimate: 3 });
      readAssistantStatus.mockResolvedValue({ state: "live" });
      const asked = readFrameData("tok", T);
      await new Promise((r) => setTimeout(r, 20));
      expect(readBalance).toHaveBeenCalledWith("tok", T); // asked while the plan is still on its way
      expect(readAssistantStatus).toHaveBeenCalledWith("tok", T);
      planAnswer(PLAN);
      const data = await asked;
      expect(data.ds).toBe(true);
      expect(data.balance).toEqual({ text: "₹1,550", low: false, minutes: 3 });
      expect(data.assistant).toBe("live");
      expect(readBalance).toHaveBeenCalledTimes(1);
      readBalance.mockResolvedValueOnce({ text: "₹0", low: false, minutesEstimate: 0, exempt: true });
      const free = await readFrameData("tok", T);
      expect(free.balance, "a billing-exempt workspace shows no balance").toBeNull();
      expect(free.wallet?.exempt, "and says that its calls are free").toBe("Calls are free");
    } finally {
      vi.unstubAllEnvs();
      readBalance.mockResolvedValue(null);
      readAssistantStatus.mockResolvedValue(null);
    }
  });
  it("without the design system v6 neither is asked", async () => {
    getPlan.mockResolvedValue(PLAN);
    getAiUsage.mockResolvedValue(USAGE);
    readToday.mockResolvedValue(TODAY);
    readBalance.mockClear();
    readAssistantStatus.mockClear();
    await readFrameData("tok", T);
    expect(readBalance).not.toHaveBeenCalled();
    expect(readAssistantStatus).not.toHaveBeenCalled();
  });
  it("a 403 on the usage (Sales, Viewer) means the card is not drawn, and the rest is still shown", async () => {
    getPlan.mockResolvedValue(PLAN);
    getAiUsage.mockRejectedValue(new ApiRequestError(403, "forbidden", "No."));
    readToday.mockResolvedValue(TODAY);
    expect(await readFrameData("tok", T)).toEqual({ plan: PLAN, usage: null, waiting: 3, ready: true, showUsage: false, live: false, logoUrl: LOGO, pack: TAB, v4: false });
  });
  it("any other failure is null for that one part only (so the frame says 'Not available yet' there) and never throws", async () => {
    getPlan.mockRejectedValue(new ApiContractError("x"));
    getAiUsage.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "down"));
    readToday.mockRejectedValue(new ApiAuthError("rejected"));
    getWorkspaceProfile.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "down"));
    expect(await readFrameData("tok", T)).toEqual({ plan: null, usage: null, waiting: null, ready: true, showUsage: true, live: false, logoUrl: null, pack: TAB, v4: false });
  });
  it("hands the menu of the workspace's business type to the frame, in the person's language", async () => {
    const id = otherPackIds().find((i) => workspacePack(i).modules.includes("fees"))!;
    getPlan.mockResolvedValue(PLAN);
    getAiUsage.mockResolvedValue(USAGE);
    readToday.mockResolvedValue(TODAY);
    readPack.mockResolvedValue(workspacePack(id, "signup", ["today", "fees"]));
    // what the API says for this business type today (the Lead Finder is added where it says available: see the school test below)
    readAvailability.mockResolvedValue({ available: false, source: null, reason: "not_for_this_business" });
    const data = await readFrameData("tok", T, "hi");
    expect(data.pack).toMatchObject({ validated: false, coreTab: "fees", modules: ["today", "fees"], name: (packFiles()[id].names as Record<string, string>).hi });
    expect(data.pack?.labels["nav.item.customers"]).toBe(packFiles()[id].labels.hi["nav.item.customers"]);
    expect(data.pack?.labels["pack.core_tab"]).toBe(packFiles()[id].labels.hi["pack.core_tab"]);
    expect(Object.keys(data.pack!.labels).every((k) => k.startsWith("nav.") || k === "pack.core_tab")).toBe(true); // only the menu's words travel to the client
  });
  it("app v4 (APP_V4=1) is in the frame, so the menu becomes the five groups; unset, it is off", async () => {
    vi.stubEnv("APP_V4", "1");
    expect((await readFrameData("tok", T)).v4).toBe(true);
    vi.stubEnv("APP_V4", "");
    expect((await readFrameData("tok", T)).v4).toBe(false);
    vi.unstubAllEnvs();
  });
  it("a pack that cannot be read, or a server with no pack routes, is null (the menu the product always had), and nothing else changes", async () => {
    getPlan.mockResolvedValue(PLAN);
    getAiUsage.mockResolvedValue(USAGE);
    readToday.mockResolvedValue(TODAY);
    readPack.mockRejectedValue(new ApiAuthError("rejected"));
    expect(await readFrameData("tok", T)).toEqual({ plan: PLAN, usage: USAGE, waiting: 3, ready: true, showUsage: true, live: false, logoUrl: LOGO, pack: null , v4: false });
  });
  it("keeps the Lead Finder's tab only where the API says it is available (switched off, or cannot be told: the module is dropped from the menu)", async () => {
    getPlan.mockResolvedValue(PLAN);
    getAiUsage.mockResolvedValue(USAGE);
    readToday.mockResolvedValue(TODAY);
    expect(FIXTURE.modules).toContain("lead_finder");
    expect((await readFrameData("tok", T)).pack?.modules).toContain("lead_finder");
    expect(readAvailability).toHaveBeenCalledWith("tok", T);
    readAvailability.mockResolvedValue({ available: false, source: null, reason: "switched_off" });
    const off = await readFrameData("tok", T);
    expect(off.pack?.modules).not.toContain("lead_finder");
    expect(off.pack?.modules.length).toBe(PACK.modules.length - 1);
    readAvailability.mockResolvedValue(null);
    expect((await readFrameData("tok", T)).pack?.modules).not.toContain("lead_finder");
    readAvailability.mockRejectedValue(new ApiAuthError("rejected"));
    expect((await readFrameData("tok", T)).pack?.modules).not.toContain("lead_finder");
  });
  it("a school gets the Lead Finder's tab only where the API says it is available (its pack lists the module since #319), and the tab says Find organisations", async () => {
    getPlan.mockResolvedValue(PLAN);
    getAiUsage.mockResolvedValue(USAGE);
    readToday.mockResolvedValue(TODAY);
    const school = workspacePack("education");
    readPack.mockResolvedValue(school);
    readAvailability.mockResolvedValue({ available: false, source: null, reason: "not_for_this_business" });
    expect((await readFrameData("tok", T)).pack?.modules).not.toContain("lead_finder");
    readAvailability.mockResolvedValue({ available: true, source: "fixture", reason: "ok", audience: "organisations" });
    const on = await readFrameData("tok", T, "en");
    expect(on.pack?.modules).toContain("lead_finder");
    expect(on.pack?.labels["nav.item.retailers"]).toBe("Find organisations");
    expect((await readFrameData("tok", T, "te")).pack?.labels["nav.item.retailers"]).toBe("సంస్థలను వెతకండి");
    // an older API without `audience`: the school fallback still says organisations
    readAvailability.mockResolvedValue({ available: true, source: "fixture", reason: "ok" });
    expect((await readFrameData("tok", T, "en")).pack?.labels["nav.item.retailers"]).toBe("Find organisations");
    // a business: "Find customers", in the person's language, whatever its pack calls the tab
    readPack.mockResolvedValue(FIXTURE);
    expect((await readFrameData("tok", T, "en")).pack?.labels["nav.item.retailers"]).toBe("Find customers");
    expect((await readFrameData("tok", T, "te")).pack?.labels["nav.item.retailers"]).toBe("కస్టమర్లను వెతకండి");
  });
  it.each(["education", "gym"])("an organisations business type (%s) has the tab too, saying Find organisations in every language (C1: the Lead Finder is on every business type)", async (type) => {
    getPlan.mockResolvedValue(PLAN);
    getAiUsage.mockResolvedValue(USAGE);
    readToday.mockResolvedValue(TODAY);
    readPack.mockResolvedValue(workspacePack(type));
    readAvailability.mockResolvedValue({ available: true, source: "fixture", reason: "ok", audience: "organisations", access: "available", searchesPerMonth: 1, searchesLeft: 1 });
    const f = await readFrameData("tok", T, "en");
    expect(f.pack?.modules).toContain("lead_finder");
    expect(f.pack?.labels["nav.item.retailers"]).toBe("Find organisations");
    expect((await readFrameData("tok", T, "te")).pack?.labels["nav.item.retailers"]).toBe("సంస్థలను వెతకండి");
  });
  // owner, 18 Nov 2026: Lead Finder on EVERY plan (one free search a month); the web follows the API's answer only, never its own plan tier
  describe.each(["free_trial", "payg", "sales_assistant", "sales_lead_finder", "early_access"])("on the %s plan", (planId) => {
    beforeEach(() => {
      getPlan.mockResolvedValue({ ...PLAN, plan: planId });
      getAiUsage.mockResolvedValue(USAGE);
      readToday.mockResolvedValue(TODAY);
      readPack.mockResolvedValue(FIXTURE);
    });
    it.each([
      ["the older answer (available, ok)", { available: true, source: "fixture", reason: "ok" }],
      ["a free search left", { available: true, source: "fixture", reason: "ok", searchesPerMonth: 1, searchesLeft: 1 }],
      ["this month's free search used up", { available: true, source: "fixture", reason: "limit_reached", searchesPerMonth: 1, searchesLeft: 0, upgrade: true }],
    ])("shows the Find customers tab: %s", async (_name, availability) => {
      readAvailability.mockResolvedValue(availability);
      const f = await readFrameData("tok", T, "en");
      expect(f.pack?.modules).toContain("lead_finder");
      expect(f.pack?.labels["nav.item.retailers"]).toBe("Find customers");
    });
    it("a Viewer (not_for_your_role) and a business type without it stay without the tab", async () => {
      readAvailability.mockResolvedValue({ available: false, source: null, reason: "not_for_your_role" });
      expect((await readFrameData("tok", T, "en")).pack?.modules).not.toContain("lead_finder");
      readAvailability.mockResolvedValue({ available: false, source: null, reason: "not_for_this_business" });
      expect((await readFrameData("tok", T, "en")).pack?.modules).not.toContain("lead_finder");
    });
  });
});
