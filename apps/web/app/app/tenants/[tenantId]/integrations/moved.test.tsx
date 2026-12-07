import { afterEach, describe, expect, it, vi } from "vitest";

/** "Connect your tools" replaces the Integrations page (7 Dec 2026): old links and bookmarks go there, with the flag unset nothing changes, and the role rule stays. */
const role = { v: "owner" };
const instagram = { v: "off" };
vi.mock("next/navigation", () => ({
  redirect: (to: string) => {
    throw new Error(`redirect:${to}`);
  },
  notFound: () => {
    throw new Error("notFound");
  },
}));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "t" }) }));
vi.mock("@/lib/api/client", async (original) => ({ ...(await original<Record<string, unknown>>()), fetchTenant: async () => ({ role: role.v, name: "Shop" }) }));
vi.mock("@/lib/api/meta-connect", () => ({ metaConnectHere: async () => ({ instagram: instagram.v, facebook: "off" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));

import IntegrationsPage from "./page";
import WhatsappPage from "./whatsapp/page";

const T = "22222222-2222-4222-8222-222222222222";
const props = (q: Record<string, string> = {}) => ({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve(q) }) as never;
const went = (p: Promise<unknown>) =>
  p.then(
    () => "drawn",
    (e: Error) => e.message,
  );

afterEach(() => {
  vi.unstubAllEnvs();
  role.v = "owner";
  instagram.v = "off";
});

describe("the Integrations page moved into Connect your tools", () => {
  it("flag on: the old address goes to the new page, for Owner and Admin", async () => {
    vi.stubEnv("CONNECT_V2_SCREENS", "1");
    for (const r of ["owner", "admin"]) {
      role.v = r;
      expect(await went(IntegrationsPage(props()))).toBe(`redirect:/app/tenants/${T}/lead-sources`);
    }
  });
  it("flag on: the old WhatsApp address goes to the WhatsApp panel", async () => {
    vi.stubEnv("CONNECT_V2_SCREENS", "1");
    expect(await went(WhatsappPage(props()))).toBe(`redirect:/app/tenants/${T}/lead-sources?tool=whatsapp`);
  });
  it("flag on: other roles keep the old page's own refusal, not a redirect", async () => {
    vi.stubEnv("CONNECT_V2_SCREENS", "1");
    role.v = "sales";
    expect(await went(IntegrationsPage(props()))).toBe("drawn");
    expect(await went(WhatsappPage(props()))).toBe("drawn");
  });
  it("flag on: a workspace with Instagram messages keeps this page (its sign-in returns here and it has no row there yet)", async () => {
    vi.stubEnv("CONNECT_V2_SCREENS", "1");
    instagram.v = "mock";
    expect(await went(IntegrationsPage(props({ instagram: "connected" })))).toBe("drawn");
  });
  it("flag unset (production today): the page is drawn as before", async () => {
    expect(await went(IntegrationsPage(props()))).toBe("drawn");
  });
});
