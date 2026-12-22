import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ role: "owner", facts: {} as Record<string, unknown>, progress: "none" }));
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

import SetupRoute from "./page";
import { guided } from "@/components/v2/app/setup/setup-test-kit";

const T = "11111111-1111-4111-8111-111111111111";
const open = (q?: string) => SetupRoute({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve(q ? { q } : {}) } as never);
const propsOf = (el: unknown) => (el as { props: { children: { props: Record<string, unknown> } } }).props.children.props;

beforeEach(() => {
  h.role = "owner";
  h.facts = guided();
  h.progress = "none";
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
});
