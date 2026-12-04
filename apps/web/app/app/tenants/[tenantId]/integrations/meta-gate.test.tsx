// @vitest-environment node
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/** What the API answers to `GET .../meta-connect` in each test: an object, or a status to refuse with. Every ask is recorded. */
let gate: unknown = 404;
const asked: string[] = [];
vi.mock("@/lib/api/client", async (original) => {
  const real = await original<typeof import("@/lib/api/client")>();
  return {
    ...real,
    fetchTenant: async () => ({ id: "t", name: "Shop", slug: "shop", role: "owner" }),
    apiRequest: async (path: string) => {
      asked.push(path);
      if (!path.endsWith("/meta-connect")) throw new Error(`unexpected ${path}`);
      if (gate === "auth") throw new real.ApiAuthError("x");
      if (typeof gate === "number") throw new real.ApiRequestError(gate, "x", "x");
      return gate;
    },
  };
});
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
const getInstagram = vi.fn();
vi.mock("@/lib/api/instagram", async (original) => ({ ...(await original<typeof import("@/lib/api/instagram")>()), getInstagram: (...a: unknown[]) => getInstagram(...a) }));
vi.mock("@/components/v2/app/integrations/InstagramCard", () => ({ InstagramCard: () => <p data-part="instagram-card" /> }));
// the lead sources page: its own reads, and the two places the Facebook switch goes, drawn as what they were given
vi.mock("../lead-desk-prelude", () => ({ leadDeskContext: async () => ({ ok: true, ctx: { accessToken: "tok" } }) }));
vi.mock("../menu-title", () => ({ menuTitle: async () => "Lead sources" }));
vi.mock("@/lib/lead-desk/sources/source", () => ({ sourcesMode: () => "on", readSources: async () => ({ mode: "ok", sources: [], unparsed: [] }) }));
vi.mock("@/lib/sources/server", () => ({ cardsMode: () => "on", sourcesApiFor: () => ({ cards: async () => ({ ok: true, data: [] }) }) }));
vi.mock("@/components/v2/app/lead-desk/LazySourceCards", () => ({ SourceCards: (p: { metaConnect?: string; metaReturn?: boolean }) => <pre data-part="cards">{JSON.stringify([p.metaConnect, p.metaReturn])}</pre> }));
vi.mock("@/components/v2/app/lead-desk/LazyLeadSources", () => ({ LazyLeadSources: (p: { metaConnect?: boolean }) => <pre data-part="list">{String(p.metaConnect)}</pre> }));
vi.mock("@/components/v2/app/lead-desk/MoreWays", () => ({ MoreWays: ({ children }: { children: React.ReactNode }) => <div>{children}</div> }));

import IntegrationsPage from "./page";
import LeadSourcesPage from "../lead-sources/page";
import { connectInstagramAction } from "./instagram-actions";

const T = "22222222-2222-4222-8222-222222222222";
const props = () => ({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve({ meta: "connected", instagram: "connected" }) }) as never;
const draw = async (flag: string, answer: unknown) => {
  vi.stubEnv("META_CONNECT_SCREENS", flag);
  gate = answer;
  return { integrations: renderToStaticMarkup(await IntegrationsPage(props())), sources: renderToStaticMarkup(await LeadSourcesPage(props())) };
};

beforeEach(() => {
  asked.length = 0;
  getInstagram.mockReset().mockResolvedValue({ state: "not_connected", username: null, problem: null, lastMessageAt: null, conversations7d: 0 });
});
afterEach(() => vi.unstubAllEnvs());

describe("the Meta connect screens only where the API says this workspace may", () => {
  it("a 404 (or any other refusal, or an answer that is not a yes) renders EXACTLY as with META_CONNECT_SCREENS unset", async () => {
    const unset = await draw("", { facebook: true, instagram: true });
    expect(asked).toEqual([]); // with the switch off nothing is asked at all
    expect(unset.integrations).not.toContain("instagram");
    expect(unset.sources).toContain("[&quot;off&quot;,false]");
    for (const flag of ["1", "mock"]) {
      for (const answer of [404, 403, 500, 503, {}, null, "yes", { facebook: "true", instagram: 1 }, { facebook: false, instagram: false }]) {
        expect(await draw(flag, answer), `${flag} ${JSON.stringify(answer)}`).toEqual(unset);
      }
    }
    expect(asked.every((p) => p === `/v1/tenants/${T}/meta-connect`)).toBe(true);
    expect(getInstagram).not.toHaveBeenCalled();
  });

  it("a named workspace gets what the answer says: Facebook now, and no Instagram card while the API says instagram false", async () => {
    const unset = await draw("", 404);
    const named = await draw("1", { facebook: true, instagram: false });
    expect(named.sources).toContain("[&quot;on&quot;,true]");
    expect(named.sources).toContain('<pre data-part="list">true</pre>');
    expect(named.integrations).toBe(unset.integrations);
    expect(getInstagram).not.toHaveBeenCalled();
    // Instagram messages are paused: a yes from the API alone draws nothing and reads nothing
    expect((await draw("1", { facebook: true, instagram: true })).integrations).toBe(unset.integrations);
    expect(getInstagram).not.toHaveBeenCalled();
    vi.stubEnv("INSTAGRAM_DM_SCREENS", "1");
    const both = await draw("1", { facebook: true, instagram: true });
    expect(both.integrations).toContain('data-part="instagram-card"');
    expect((await draw("mock", { facebook: true, instagram: false })).sources).toContain("[&quot;mock&quot;,true]");
  });

  it("while Instagram messages are paused every Instagram move is refused, even where the API says yes", async () => {
    vi.stubEnv("META_CONNECT_SCREENS", "1");
    gate = { facebook: true, instagram: true };
    expect(await connectInstagramAction(T)).toEqual({ ok: false, error: "forbidden" });
  });

  it("an Instagram move is refused for a workspace the API does not name, with the switch on", async () => {
    vi.stubEnv("INSTAGRAM_DM_SCREENS", "1");
    vi.stubEnv("META_CONNECT_SCREENS", "1");
    for (const answer of [404, { facebook: true, instagram: false }]) {
      gate = answer;
      expect(await connectInstagramAction(T)).toEqual({ ok: false, error: "forbidden" });
    }
  });
});
