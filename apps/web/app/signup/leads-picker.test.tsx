import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("./actions", () => ({ signUp: vi.fn() }));
vi.mock("./oauth-actions", () => ({ continueWithProvider: vi.fn() }));
vi.mock("@/design/fonts", () => ({ v2FontClassName: () => "font-vars" }));
vi.mock("@/lib/api/policy", async (orig) => ({ ...(await orig<typeof import("@/lib/api/policy")>()), getCurrentPolicies: async () => ({ terms: "2026-10-27", privacy: "2026-10-27" }) }));
const packList = vi.fn();
const templates = vi.fn();
vi.mock("@/lib/api/pack", async (orig) => ({ ...(await orig<typeof import("@/lib/api/pack")>()), listPacks: () => packList(), getAuthProviders: async () => ({ google: true, facebook: true }) }));
vi.mock("@/lib/api/lead-templates", () => ({ listLeadTemplates: () => templates() }));

import { parsePackSummary } from "@/lib/api/pack";
import { forgetTemplates } from "@/lib/lead-desk/source";
import { MOCK_TEMPLATES, toPackSummary } from "@/lib/lead-desk/templates";
import { packsWire } from "@/lib/packs/pack-test-kit";

import SignupPage from "./page";

const props = (query: Record<string, string | undefined> = {}) => ({ searchParams: Promise.resolve(query), params: Promise.resolve({}) }) as never;
// the API now lists the nine too: the deep ones are the rest. (The generic pack of "Other" (job DT) is not one of them: the API calls it "other", which this file adds itself where it needs it.)
const DEEP = packsWire().packs.map(parsePackSummary).filter((p) => p.packId !== "general_business" && !MOCK_TEMPLATES.some((t) => t.packId === p.packId));

beforeEach(() => {
  forgetTemplates(); // (the server keeps the template list for ten minutes: each test starts without it)
  vi.clearAllMocks();
  vi.unstubAllEnvs();
  packList.mockResolvedValue([...DEEP, ...MOCK_TEMPLATES.map(toPackSummary)]);
  templates.mockResolvedValue([...MOCK_TEMPLATES]);
});
afterEach(cleanup);

// the types are boxed tiles in groups (29 Nov 2026): a tile carries data-pack-card, a group is a section with its heading
// since 14 Dec 2026 the full list opens on demand ("More types", owner: one screen): these read the opened list
const optionIds = () => Array.from(document.querySelectorAll('[data-part="type-list"] [data-pack-card]')).map((e) => e.getAttribute("data-pack-card"));
const groupLabels = () => Array.from(document.querySelectorAll("[data-group] h3")).map((h) => h.textContent);
const openList = async () => {
  fireEvent.click(screen.getByRole("button", { name: "More types" }));
  await screen.findAllByRole("radio");
};

describe("sign-up step 1: one list, grouped (Built especially for / Businesses with enquiries / Other)", () => {
  it("with the leads flag off the types are one plain group, and the templates are not asked", async () => {
    render(await SignupPage(props()));
    await openList();
    expect(optionIds()).toEqual([...DEEP, ...MOCK_TEMPLATES].map((p) => ("packId" in p ? p.packId : "")));
    expect(groupLabels()).toEqual(["Business types"]);
    expect(templates).not.toHaveBeenCalled();
  });
  it("with the flag on the types with their own pages and the nine with enquiries are two groups, in that order", async () => {
    vi.stubEnv("LEADS_SCREENS", "1");
    render(await SignupPage(props()));
    await openList();
    const ids = optionIds();
    expect(ids).toEqual([...DEEP.map((p) => p.packId), ...MOCK_TEMPLATES.map((t) => t.packId)]);
    expect(groupLabels()).toEqual(["Built especially for", "Businesses with enquiries"]);
  });
  it("a business type the API lists as 'Other' is the last group, and choosing it goes on to step 2 like any other", async () => {
    vi.stubEnv("LEADS_SCREENS", "1");
    packList.mockResolvedValue([...DEEP, ...MOCK_TEMPLATES.map(toPackSummary), { ...toPackSummary(MOCK_TEMPLATES[0]), packId: "other", names: { en: "Other business" }, summary: { en: "x" } }]);
    render(await SignupPage(props()));
    await openList();
    expect(optionIds().at(-1)).toBe("other");
    expect(groupLabels().at(-1)).toBe("Other");
    fireEvent.click(document.querySelector('[data-part="type-picks"] [data-pack-card="other"]')!);
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(push).toHaveBeenCalledWith("/signup?type=other");
  });
  it("one of the nine chosen goes to step 2 (the sign-in choices) as an ordinary business type", async () => {
    vi.stubEnv("LEADS_SCREENS", "1");
    render(await SignupPage(props({ type: "clinic" })));
    expect(document.querySelector("[data-chosen-pack=clinic]")).not.toBeNull();
    expect(screen.getAllByText(/clinic/i).length).toBeGreaterThan(0);
  });
  it("if the templates cannot be read the sign-up shows the business types as the API lists them, in one group", async () => {
    vi.stubEnv("LEADS_SCREENS", "1");
    templates.mockRejectedValueOnce(new Error("down"));
    render(await SignupPage(props()));
    await openList();
    expect(optionIds()).toHaveLength(DEEP.length + MOCK_TEMPLATES.length);
    expect(groupLabels()).toEqual(["Business types"]);
  });
  it("in the test screens the made-up nine work even when the real API does not list them", async () => {
    vi.stubEnv("LEADS_SCREENS", "mock");
    packList.mockResolvedValue(DEEP);
    render(await SignupPage(props({ type: "gym" })));
    expect(document.querySelector("[data-chosen-pack=gym]")).not.toBeNull();
  });
});
