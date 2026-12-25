import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ pack: { packId: "clinic" } as { packId: string } | null, role: "owner", facts: {} as Record<string, unknown>, progress: "none", knows: { available: true, items: [], notesFit: true, setupDraft: true } as unknown, knowsCalls: 0 }));
vi.mock("next/navigation", () => ({
  redirect: (to: string) => {
    throw new Error(`redirect ${to}`);
  },
  notFound: () => {
    throw new Error("notFound");
  },
}));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok", id: "u" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: h.role, name: "Asha" }) }));
vi.mock("../setup-data", () => ({ readSetupFacts: async () => h.facts }));
vi.mock("@/lib/packs/read", () => ({ readPackCached: async () => h.pack }));
vi.mock("../setup-progress", () => ({ readSetupProgress: async () => h.progress }));
vi.mock("../setup-bind", () => ({ setupActionsFor: () => ({}) }));
vi.mock("../setup-actions", () => ({ markSetupAction: async () => ({ ok: true }) }));
vi.mock("../setup-draft-actions", () => ({ setupDraftAction: async () => ({ ok: false, code: "failed" }), setupConfirmAction: async () => ({ ok: false, code: "failed" }), setupKnowsAction: async () => null }));
// the one-go start follows the assistant's own list (C1 #1709: knows `setup_draft`); the page sends no probe of its own any more
vi.mock("@/lib/api/assistant-knows", async (orig) => ({ ...(await orig<typeof import("@/lib/api/assistant-knows")>()), readKnows: async () => { h.knowsCalls += 1; if (h.knows instanceof Error) throw h.knows; return h.knows; } }));

const fetchDoor = vi.fn();
vi.mock("@/lib/api/real-data-door", async (orig) => ({ ...(await orig<typeof import("@/lib/api/real-data-door")>()), fetchDoor: () => fetchDoor() }));

import { DOOR_VERSION } from "@/lib/door/door";

import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";

import SetupRoute from "./page";
import { guided } from "@/components/v2/app/setup/setup-test-kit";
import { OneGoEntry } from "@/components/v2/app/setup/onego/OneGoEntry";

const T = "11111111-1111-4111-8111-111111111111";
const open = (q?: string) => SetupRoute({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve(q ? { q } : {}) } as never);
const propsOf = (el: unknown) => (el as { props: { children: { props: Record<string, unknown> } } }).props.children.props;

beforeEach(() => {
  h.pack = { packId: "clinic" };
  fetchDoor.mockReset().mockRejectedValue(new Error("down"));
  h.role = "owner";
  h.facts = guided();
  h.progress = "none";
  h.knows = { available: true, items: [], notesFit: true, setupDraft: true };
  h.knowsCalls = 0;
});

describe("/setup (guided setup v1)", () => {
  it("?q= opens that question; the progress cookie is handed to the wizard", async () => {
    h.progress = "started";
    const p = propsOf(await open("promises"));
    expect(p.q).toBe("promises");
    expect(p.progress).toBe("started");
  });
  it("hands the last screen the way to the four ticks while they are open to the Owner; unread, open or an Admin: nothing", async () => {
    const closed = { open: false, available: true, statementsVersion: DOOR_VERSION, acceptedVersion: null, acceptedAt: null, needsSpecialReview: false, canAccept: true };
    const shown = async () => { const door = propsOf(await open()).door as ReactElement | null; return door ? renderToStaticMarkup(door) : ""; };
    expect(await shown()).toBe("");
    fetchDoor.mockResolvedValue(closed);
    expect(await shown()).toContain(`href="/app/tenants/${T}/customers/new#door"`); // LEADS_SCREENS is off here: the box on Add a customer
    vi.stubEnv("LEADS_SCREENS", "1");
    expect(await shown()).toContain(`href="/app/tenants/${T}/add-lead#door"`);
    vi.unstubAllEnvs();
    fetchDoor.mockResolvedValue({ ...closed, open: true, canAccept: false });
    expect(await shown()).toBe("");
    fetchDoor.mockResolvedValue(closed);
    h.role = "admin";
    expect(await shown()).toBe("");
  });
  it("the Owner's never-say question gets the business type's ready phrases, in the shop's calling languages in their order (the type comes from the registry)", async () => {
    const facts = propsOf(await open("promises")).facts as { neverIdeas: Record<string, string[]> };
    expect(Object.keys(facts.neverIdeas)).toEqual(["te", "en"]); // guided(): languages te, en
    expect(facts.neverIdeas.en).toContain("guaranteed cure");
    expect(facts.neverIdeas.te.length).toBeGreaterThanOrEqual(4);
  });
  it("a business type that cannot be read gets the plain phrases; an Admin is not asked the question, so nothing is read for it", async () => {
    h.pack = null;
    const plain = (propsOf(await open("promises")).facts as { neverIdeas: Record<string, string[]> }).neverIdeas.en;
    expect(plain).toContain("free delivery");
    expect(plain).not.toContain("guaranteed cure");
    h.role = "admin";
    h.facts = guided({ role: "admin", talk: null });
    expect((propsOf(await open()).facts as { neverIdeas?: unknown }).neverIdeas).toBeUndefined();
  });
  it("a textile shop's 'what you sell' is the saree step", async () => {
    h.facts = guided({ sell: { style: "products", catalogue: true } });
    expect(propsOf(await open("sell")).q).toBe("saree");
  });
  it("a question this workspace is not asked goes to the page that always held it (never a dead end)", async () => {
    h.role = "admin";
    h.facts = guided({ role: "admin", talk: null });
    await expect(open("promises")).rejects.toThrow(`redirect /app/tenants/${T}/ai-team/training?section=rules`);
    h.facts = guided({ sell: { style: "products", catalogue: false } });
    await expect(open("saree")).rejects.toThrow(`redirect /app/tenants/${T}/catalogue`);
    await expect(open("sell")).rejects.toThrow(`redirect /app/tenants/${T}/what-you-sell`);
  });
  it("an unknown q is ignored; Sales and Viewer go back to Today", async () => {
    expect(propsOf(await open("nope")).q).toBeNull();
    h.role = "sales";
    await expect(open()).rejects.toThrow(`redirect /app/tenants/${T}`);
  });
  it("the one-go start sits in the first screen's slot with its words, the actions bound to this workspace and the name and town read", async () => {
    h.facts = guided({ profile: { name: "Sri Silks", town: "", languages: ["te"], address: { line: "", area: "", pincode: "" } } });
    const start = propsOf(await open()).start as { type: unknown; props: Record<string, unknown> };
    expect(start.type).toBe(OneGoEntry);
    expect(start.props.tenantId).toBe(T);
    expect(start.props.profile).toEqual({ name: "Sri Silks", town: "" }); // only the town missing: the name is not asked again
    expect(Object.keys(start.props.actions as object).sort()).toEqual(["confirm", "draft", "knows"]);
    expect((start.props.words as Record<string, string>)["og.tell.title"]).toBe("Tell me about your business in one go");
    expect(start.props.owner).toBe(true);
    h.role = "admin";
    expect((propsOf(await open()).start as { props: Record<string, unknown> }).props.owner).toBe(false); // an Admin sets no amounts: not sent to change prices
  });
  it("an older API (knows without setup_draft): no one-go start, the step-by-step questions as they were", async () => {
    h.knows = { available: true, items: [], notesFit: true };
    const p = propsOf(await open());
    expect(p.start).toBeNull();
    expect(p.facts).toEqual({ ...h.facts, neverIdeas: expect.any(Object) }); // the facts as read, and the ready never-say phrases beside them
    expect(h.knowsCalls).toBe(1);
  });
  it("setup_draft also counts in an available=false answer; knows unreadable (null) or failing = unknown: the start stays (a 404 from the draft takes it away later), never a broken page", async () => {
    h.knows = { available: false, setupDraft: true };
    expect(propsOf(await open()).start).not.toBeNull();
    h.knows = { available: false };
    expect(propsOf(await open()).start).toBeNull();
    h.knows = null;
    expect(propsOf(await open()).start).not.toBeNull();
    h.knows = new Error("down");
    expect(propsOf(await open()).start).not.toBeNull();
  });
  it("a knows read slower than 1.5 s counts as unknown: the start stays", async () => {
    vi.useFakeTimers();
    try {
      h.knows = new Promise(() => {});
      const page = open();
      await vi.advanceTimersByTimeAsync(1600);
      expect(propsOf(await page).start).not.toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });
});
