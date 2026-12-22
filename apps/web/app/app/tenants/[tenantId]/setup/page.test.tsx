import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ role: "owner", facts: {} as Record<string, unknown>, progress: "none", draftThere: true }));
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
vi.mock("../setup-progress", () => ({ readSetupProgress: async () => h.progress }));
vi.mock("../setup-bind", () => ({ setupActionsFor: () => ({}) }));
vi.mock("../setup-actions", () => ({ markSetupAction: async () => ({ ok: true }) }));
vi.mock("../setup-draft-actions", () => ({ setupDraftAction: async () => ({ ok: false, code: "failed" }), setupConfirmAction: async () => ({ ok: false, code: "failed" }), setupKnowsAction: async () => null }));
vi.mock("@/lib/api/setup-draft", async (orig) => ({ ...(await orig<typeof import("@/lib/api/setup-draft")>()), setupDraftThere: async () => h.draftThere }));

import SetupRoute from "./page";
import { guided } from "@/components/v2/app/setup/setup-test-kit";
import { OneGoEntry } from "@/components/v2/app/setup/onego/OneGoEntry";

const T = "11111111-1111-4111-8111-111111111111";
const open = (q?: string) => SetupRoute({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve(q ? { q } : {}) } as never);
const propsOf = (el: unknown) => (el as { props: { children: { props: Record<string, unknown> } } }).props.children.props;

beforeEach(() => {
  h.role = "owner";
  h.facts = guided();
  h.progress = "none";
  h.draftThere = true;
});

describe("/setup (guided setup v1)", () => {
  it("?q= opens that question; the progress cookie is handed to the wizard", async () => {
    h.progress = "started";
    const p = propsOf(await open("promises"));
    expect(p.q).toBe("promises");
    expect(p.progress).toBe("started");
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
  });
  it("an older API (the draft's address is 404): no one-go start, the step-by-step questions as they were", async () => {
    h.draftThere = false;
    const p = propsOf(await open());
    expect(p.start).toBeNull();
    expect(p.facts).toEqual(h.facts);
  });
});
